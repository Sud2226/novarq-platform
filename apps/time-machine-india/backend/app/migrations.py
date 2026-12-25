"""Versioned, additive schema migrations (SQLite + PostgreSQL).

`create_all()` creates missing tables but never alters existing ones, so columns added to existing
tables are applied here. Every step is idempotent (checks the live schema first), recorded in
`schema_migrations`, and run under a Postgres advisory lock so the API and workers can start together.
Nothing here drops or rewrites data.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection

log = logging.getLogger(__name__)
LOCK_ID = 7_202_612


def _add_columns(conn: Connection, table: str, cols: dict[str, tuple[str, str]]) -> None:
    """cols: name -> (sqlite_type_and_default, postgres_type_and_default)."""
    existing = {c["name"] for c in inspect(conn).get_columns(table)}
    pg = conn.dialect.name == "postgresql"
    for name, (lite, post) in cols.items():
        if name not in existing:
            conn.execute(text(f'ALTER TABLE {table} ADD COLUMN {name} {post if pg else lite}'))
            log.info("migration: added %s.%s", table, name)


def m1_baseline(conn: Connection) -> None:
    """Tables that existed before versioned migrations (created by create_all)."""


def m2_instagram_integration(conn: Connection) -> None:
    _add_columns(conn, "instagram_accounts", {
        "name": ("VARCHAR(200) NOT NULL DEFAULT ''", "VARCHAR(200) NOT NULL DEFAULT ''"),
        "profile_picture_url": ("TEXT NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
        "media_count": ("INTEGER", "INTEGER"),
        "is_default": ("BOOLEAN NOT NULL DEFAULT 0", "BOOLEAN NOT NULL DEFAULT FALSE"),
        "app_id": ("VARCHAR(40) NOT NULL DEFAULT ''", "VARCHAR(40) NOT NULL DEFAULT ''"),
        "last_sync_at": ("TIMESTAMP", "TIMESTAMP WITH TIME ZONE"),
        "last_error": ("TEXT NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
        "reauth_required": ("BOOLEAN NOT NULL DEFAULT 0", "BOOLEAN NOT NULL DEFAULT FALSE"),
        "permission_checks": ("JSON NOT NULL DEFAULT '{}'", "JSON NOT NULL DEFAULT '{}'::json"),
    })
    _add_columns(conn, "oauth_states", {
        "redirect_uri": ("VARCHAR(400) NOT NULL DEFAULT ''", "VARCHAR(400) NOT NULL DEFAULT ''"),
        "app_id": ("VARCHAR(40) NOT NULL DEFAULT ''", "VARCHAR(40) NOT NULL DEFAULT ''"),
        "expected_account_id": ("INTEGER", "INTEGER"),
    })
    # Existing installs: the oldest active account becomes the default publishing account.
    has_default = conn.execute(text("SELECT COUNT(*) FROM instagram_accounts WHERE is_default = :t"), {"t": True}).scalar()
    if not has_default:
        first = conn.execute(text("SELECT id FROM instagram_accounts WHERE active = :t ORDER BY id LIMIT 1"), {"t": True}).scalar()
        if first is not None:
            conn.execute(text("UPDATE instagram_accounts SET is_default = :t WHERE id = :i"), {"t": True, "i": first})


def m3_unified_login(conn: Connection) -> None:
    if inspect(conn).has_table("integration_settings"):  # otherwise create_all() creates it complete
        _add_columns(conn, "integration_settings", {
            "config_id": ("VARCHAR(40) NOT NULL DEFAULT ''", "VARCHAR(40) NOT NULL DEFAULT ''"),
        })


def m4_trend_intelligence(conn: Connection) -> None:
    """New trend tables come from create_all(); these link reels and episodes to them."""
    if not inspect(conn).has_table("episodes"):
        return  # create_all() creates both tables complete
    _add_columns(conn, "episodes", {"language": ("VARCHAR(8) NOT NULL DEFAULT 'en'", "VARCHAR(8) NOT NULL DEFAULT 'en'")})
    _add_columns(conn, "reels", {"trend_topic_id": ("INTEGER", "INTEGER"), "predicted_score": ("FLOAT", "DOUBLE PRECISION")})


def m5_social_publishing(conn: Connection) -> None:
    """New social tables come from create_all(); these extend sign-ins and long-video scenes."""
    s = ("VARCHAR(200) NOT NULL DEFAULT ''",) * 2
    if inspect(conn).has_table("oauth_states"):
        _add_columns(conn, "oauth_states", {"platform": ("VARCHAR(20) NOT NULL DEFAULT 'instagram'",) * 2, "owner": s, "owner_name": s, "return_to": s, "verifier": s})
    if inspect(conn).has_table("studio_scenes"):
        _add_columns(conn, "studio_scenes", {"chapter": s})


def m6_all_spending(conn: Connection) -> None:
    """Which part of the app paid. What Grok reported for series reels made before this is copied in, once."""
    if not inspect(conn).has_table("ai_usage"):
        return
    _add_columns(conn, "ai_usage", {"area": ("VARCHAR(12) NOT NULL DEFAULT 'studio'",) * 2})
    if not inspect(conn).has_table("reels"):
        return
    for rid, stages, updated in conn.execute(text("SELECT id, stages, updated_at FROM reels")).all():
        stages = json.loads(stages) if isinstance(stages, str) else stages or {}
        for name, kind in (("images", "image"), ("video", "video")):
            st = stages.get(name) if isinstance(stages, dict) else None
            usd = st.get("cost_usd") if isinstance(st, dict) else None
            if isinstance(usd, (int, float)) and usd > 0:
                provider = next((p for p in str(st.get("provider") or "").split(",") if p.startswith("xai:")), "xai:unknown")
                conn.execute(text("INSERT INTO ai_usage (kind, area, provider, units, unit, estimated_usd, actual_usd, status, message, username, at) VALUES (:k, 'series', :p, 1, 'stage', :u, :u, 'ok', :m, '', :t)"),
                             {"k": kind, "p": provider[:80], "u": float(usd), "m": f"reel {rid}, from its saved record", "t": updated})


MIGRATIONS = [(1, m1_baseline), (2, m2_instagram_integration), (3, m3_unified_login), (4, m4_trend_intelligence), (5, m5_social_publishing), (6, m6_all_spending)]


def run(engine) -> list[int]:
    applied_now: list[int] = []
    with engine.begin() as conn:
        pg = conn.dialect.name == "postgresql"
        if pg:
            conn.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": LOCK_ID})
        conn.execute(text("CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, applied_at VARCHAR(40) NOT NULL)"))
        done = {r[0] for r in conn.execute(text("SELECT version FROM schema_migrations"))}
        for version, fn in MIGRATIONS:
            if version in done:
                continue
            fn(conn)
            conn.execute(text("INSERT INTO schema_migrations (version, applied_at) VALUES (:v, :t)"),
                         {"v": version, "t": datetime.now(timezone.utc).isoformat()})
            applied_now.append(version)
    if applied_now:
        log.info("schema migrations applied: %s", applied_now)
    return applied_now
