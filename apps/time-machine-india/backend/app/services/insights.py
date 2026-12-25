"""Pull real Instagram insights for published reels (no numbers are ever estimated or invented)."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import session_scope
from ..jobs import handler, job_log
from ..models import AccountSnapshot, Episode, Fact, InstagramAccount, MediaInsight, PublishJob, PublishStatus, Reel, Series
from ..security import decrypt_token
from . import instagram as ig
from .ig_integration import apply_profile, record_api_error

KEYS = ["views", "reach", "likes", "comments", "shares", "saved", "total_interactions"]


@handler("refresh_insights")
def refresh_insights(job_id: int | None = None, reel_id: int | None = None, **_) -> None:
    metrics = [m.strip() for m in get_settings().instagram_media_metrics.split(",") if m.strip()]
    since = datetime.now(timezone.utc) - timedelta(days=90)
    with ig.http_client() as http, session_scope() as s:
        tokens: dict[int, str] = {}
        for acct in s.scalars(select(InstagramAccount).where(InstagramAccount.active.is_(True))).all():
            if acct.reauth_required:
                continue
            tokens[acct.id] = decrypt_token(acct.access_token_enc)
            try:
                me = ig.InstagramClient(tokens[acct.id], http).profile(acct.ig_user_id)
                apply_profile(acct, me)
                s.add(AccountSnapshot(account_id=acct.id, followers_count=me.get("followers_count"), media_count=me.get("media_count")))
            except ig.IGError as e:
                if ig.is_token_error(e):
                    record_api_error(acct, e)
                job_log(job_id, f"account {acct.username}: {e}")
        q = select(PublishJob).where(PublishJob.status == PublishStatus.published.value, PublishJob.published_at >= since)
        if reel_id:
            q = q.where(PublishJob.reel_id == reel_id)
        for pj in s.scalars(q).all():
            tok = tokens.get(pj.account_id)
            if not tok or not pj.media_id:
                continue
            try:
                api = ig.InstagramClient(tok, http)
                data = api.media_insights(pj.media_id, metrics)
                if not pj.permalink:
                    pj.permalink = api.media(pj.media_id).get("permalink", "")
                s.add(MediaInsight(publish_job_id=pj.id, metrics=data))
            except ig.IGError as e:
                job_log(job_id, f"media {pj.media_id}: {e}")


def latest_by_job(db: Session) -> dict[int, dict]:
    out: dict[int, dict] = {}
    for mi in db.scalars(select(MediaInsight).order_by(MediaInsight.fetched_at)).all():
        out[mi.publish_job_id] = mi.metrics or {}
    return out


def summary(db: Session, accounts: set[int] | None = None) -> dict:
    latest = latest_by_job(db)
    totals = {k: 0 for k in KEYS}
    rows = []
    by = {"series": defaultdict(lambda: defaultdict(float)), "year": defaultdict(lambda: defaultdict(float)),
          "category": defaultdict(lambda: defaultdict(float))}
    for pj in db.scalars(select(PublishJob).where(PublishJob.status == PublishStatus.published.value)).all():
        if accounts is not None and pj.account_id not in accounts:
            continue
        m = latest.get(pj.id, {})
        reel = db.get(Reel, pj.reel_id)
        ep = db.get(Episode, reel.episode_id)
        ser = db.get(Series, ep.series_id)
        facts = [db.get(Fact, f) for f in reel.fact_ids or []]
        for k in KEYS:
            totals[k] += m.get(k) or 0
        year = ep.focus_year or (min((f.year for f in facts if f), default=None))
        dims = {"series": [ser.title], "year": [str(year)] if year else [], "category": sorted({f.category for f in facts if f})}
        for dim, keys in dims.items():
            for key in keys:
                agg = by[dim][key]
                agg["reels"] += 1
                for k in ("views", "shares", "saved", "comments", "reach"):
                    agg[k] += m.get(k) or 0
        rows.append({"publish_job_id": pj.id, "reel_id": reel.id, "title": reel.title, "series": ser.title,
                     "published_at": pj.published_at.isoformat() if pj.published_at else None, "permalink": pj.permalink,
                     "metrics": m, "has_insights": bool(m)})
    interactions = sum((totals[k] or 0) for k in ("likes", "comments", "shares", "saved"))
    eng_rate = round(100 * interactions / totals["reach"], 2) if totals["reach"] else None
    snaps = [x for x in db.scalars(select(AccountSnapshot).order_by(AccountSnapshot.fetched_at)).all() if accounts is None or x.account_id in accounts]
    growth = None
    if len(snaps) >= 2 and snaps[0].followers_count is not None and snaps[-1].followers_count is not None:
        growth = snaps[-1].followers_count - snaps[0].followers_count
    def table(dim):
        return sorted(({"key": k, **{kk: round(v, 1) for kk, v in d.items()},
                        "avg_views": round(d["views"] / d["reels"], 1) if d["reels"] else 0} for k, d in by[dim].items()),
                      key=lambda r: -r["avg_views"])
    return {"totals": totals, "engagement_rate_pct": eng_rate, "follower_growth": growth,
            "followers": snaps[-1].followers_count if snaps else None,
            "reels": rows, "by_series": table("series"), "by_year": table("year"), "by_category": table("category"),
            "has_data": any(r["has_insights"] for r in rows)}


def weekly_report(db: Session, accounts: set[int] | None = None) -> dict:
    data = summary(db, accounts)
    week_ago = datetime.now(timezone.utc) - timedelta(days=7)
    recent = [r for r in data["reels"] if r["published_at"] and datetime.fromisoformat(r["published_at"]).replace(tzinfo=timezone.utc) >= week_ago]
    suggestions = []
    if data["by_category"]:
        best = data["by_category"][0]
        suggestions.append(f"'{best['key']}' episodes average {best['avg_views']:.0f} views per reel so far — queue another episode in that category.")
    if data["by_year"]:
        suggestions.append(f"{data['by_year'][0]['key']} is the best-performing year so far; consider a deeper Part 2 on it.")
    if not data["has_data"]:
        suggestions.append("No Instagram insights yet. Publish a reel and refresh insights to get data-backed suggestions.")
    return {"window_days": 7, "published_this_week": len(recent), "reels": recent, "suggestions": suggestions,
            "note": "Suggestions reflect past performance only; they are not predictions of future reach."}
