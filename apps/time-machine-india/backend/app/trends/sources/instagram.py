"""Instagram through Meta's own API and the already-connected account: hashtag top posts and public business profiles.

Meta offers no list of trending Reels or audio, so none is claimed. Hashtag search and business discovery need
Meta to approve 'Instagram Public Content Access' for the app.
"""
from __future__ import annotations

import re
from collections import Counter
from datetime import timedelta

import httpx
from sqlalchemy import select

from ...security import decrypt_token
from ...services import instagram as ig
from ..models import TrackedHashtag
from ..util import now, utc
from . import Signal, SourceError, SourceInfo

INFO = SourceInfo("instagram", "Instagram hashtags", 1440, "Top public posts for the hashtags you track, and the hashtags used with them",
                  "A connected Instagram account and Meta's approval for Instagram Public Content Access",
                  "At most 30 different hashtags in 7 days. No trending audio, no global Reels chart.")
WEEKLY_TAGS = 30
TAG = re.compile(r"#([\w\u0900-\u097F]+)")


def _account(db):
    from ...services.ig_integration import default_account

    a = default_account(db)
    if a is None or not a.active or a.reauth_required:
        raise SourceError("Connect an Instagram account first (Settings → Integrations → Instagram)")
    return a


def configured() -> bool:
    from ...db import session_scope

    try:
        with session_scope() as db:
            _account(db)
        return True
    except SourceError:
        return False


def explain(e: ig.IGError) -> str:
    if ig.is_permission_error(e):
        return "Meta hasn't approved 'Instagram Public Content Access' for your app yet (Meta App Dashboard → App Review)"
    return str(e)


def client(db, http: httpx.Client):
    a = _account(db)
    return a.ig_user_id, ig.InstagramClient(decrypt_token(a.access_token_enc), http)


def analyse(posts: list[dict], own: str) -> dict:
    scored = [(p.get("like_count") or 0) + (p.get("comments_count") or 0) for p in posts]
    tags = Counter(t.lower() for p in posts for t in set(TAG.findall(p.get("caption") or "")) if t.lower() != own)
    kinds = Counter(p.get("media_type", "") for p in posts)
    return {"posts": len(posts), "avg_interactions": round(sum(scored) / len(scored), 1) if scored else 0, "related": tags.most_common(12), "formats": dict(kinds),
            "top": [{"permalink": p.get("permalink"), "caption": (p.get("caption") or "")[:140], "likes": p.get("like_count"), "comments": p.get("comments_count"),
                     "type": p.get("media_type")} for p in sorted(posts, key=lambda p: -((p.get("like_count") or 0) + (p.get("comments_count") or 0)))[:5]]}


def fetch(http: httpx.Client, db) -> tuple[list[Signal], int]:
    user_id, api = client(db, http)
    week = now() - timedelta(days=7)
    tags = db.scalars(select(TrackedHashtag).where(TrackedHashtag.active.is_(True)).order_by(TrackedHashtag.last_queried_at.is_(None).desc(), TrackedHashtag.id)).all()
    recent = {t.id for t in db.scalars(select(TrackedHashtag)).all() if t.last_queried_at and utc(t.last_queried_at) > week}
    out, units = [], 0
    for t in tags:
        if t.id not in recent and len(recent) >= WEEKLY_TAGS:
            t.last_error = "Waiting: Meta allows 30 different hashtags in 7 days"
            continue
        try:
            if not t.ig_hashtag_id:
                t.ig_hashtag_id = str(api._get("ig_hashtag_search", user_id=user_id, q=t.tag)["data"][0]["id"])
                units += 1
            recent.add(t.id)
            t.last_queried_at = now()
            posts = api._get(f"{t.ig_hashtag_id}/top_media", user_id=user_id, limit=50,
                             fields="id,caption,media_type,like_count,comments_count,permalink,timestamp").get("data", [])
            units += 1
        except ig.IGError as e:
            if ig.is_permission_error(e) or ig.is_token_error(e):
                raise SourceError(explain(e)) from e
            t.last_error = str(e)[:300]
            continue
        except (KeyError, IndexError):
            t.last_error = "Instagram doesn't know this hashtag"
            continue
        t.stats, t.last_error = {**analyse(posts, t.tag), "at": now().isoformat()}, ""
        out.append(Signal(title=f"#{t.tag}", source=INFO.key, kind="hashtag", external_id=t.tag, url=f"https://www.instagram.com/explore/tags/{t.tag}/", publisher="Instagram",
                          evidence_title=f"Top {len(posts)} public posts", context=" ".join(k for k, _ in t.stats["related"]),
                          metrics=[("avg_interactions", t.stats["avg_interactions"], now().replace(minute=0, second=0, microsecond=0))]))
    return out, units
