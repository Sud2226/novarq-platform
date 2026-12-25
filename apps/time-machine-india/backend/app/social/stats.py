"""Numbers from the platforms' own APIs. None means the platform doesn't provide it, and it is shown that way, never as zero."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import session_scope
from ..jobs import enqueue
from ..models import Job, MediaInsight, PublishJob, Reel
from ..trends.util import now, utc
from . import engine, ingest
from .access import mirror_instagram
from .adapters import ADAPTERS, SocialError
from .models import PublicationStat, PublicationTarget, SocialAccount, SocialAccountStat, SocialNotice
from .platforms import FORMATS, LABELS

log = logging.getLogger("tm.social")
METRICS = {  # what each platform can give for one post
    "instagram": ["views", "reach", "likes", "comments", "shares", "saves", "engagement", "average_watch_seconds"],
    "youtube": ["views", "watch_minutes", "average_watch_seconds", "subscribers_gained", "likes", "comments", "shares", "impressions", "click_rate"],
    "facebook": ["views", "reach", "engagement", "likes", "comments", "shares", "average_watch_seconds"],
}
YT_KEEP = timedelta(days=30)  # YouTube's rules for stored numbers that can no longer be refreshed


def today(at: datetime | None = None) -> str:
    return f"{(at or now()).astimezone(ZoneInfo(get_settings().timezone)):%Y-%m-%d}"


def _put(db: Session, model, key: dict, metrics: dict) -> None:
    row = db.scalar(select(model).filter_by(**key, day=today()))
    if row:
        row.metrics = metrics
    else:
        db.add(model(**key, day=today(), metrics=metrics))


def refresh(account_id: int | None = None, say=lambda m: None) -> int:
    """One account's trouble never stops the others."""
    with session_scope() as db:
        mirror_instagram(db)
        q = select(SocialAccount.id).where(SocialAccount.active.is_(True), SocialAccount.reauth_required.is_(False))
        ids = list(db.scalars(q.where(SocialAccount.id == account_id) if account_id else q).all())
    n = 0
    for aid in ids:
        with session_scope() as db:
            a = db.get(SocialAccount, aid)
            ad = ADAPTERS[a.platform]
            try:
                token = ad.token(db, a)
                m = ad.account_stats(a, token)
                a.stats, a.last_sync_at, a.last_error = {**(a.stats or {}), **m}, now(), ""
                _put(db, SocialAccountStat, {"account_id": aid}, m)
                n += 1
            except SocialError as e:
                a.last_error = str(e)[:500]
                if e.kind == "reauth":
                    a.reauth_required = True
                    engine.notice(db, a.owner, "bad", f"Sign in to {LABELS[a.platform]}, {a.name} again to keep posting and seeing results.", "/accounts", f"reauth-{a.id}")
                say(f"{a.name}: {e}")
                continue
            except Exception as e:  # noqa: BLE001
                log.exception("stats for account %s", aid)
                say(f"{a.name}: unexpected answer ({type(e).__name__})")
                continue
            posts = [(t.id, t.external_id, t.format, dict(t.state or {})) for t in db.scalars(select(PublicationTarget).where(PublicationTarget.account_id == aid, PublicationTarget.status == "published", PublicationTarget.external_id != "", PublicationTarget.published_at >= now() - timedelta(days=90))).all()]
        for tid, ext, fmt, state in posts:
            try:
                m = ad.post_stats(a, token, ext, fmt, state)
            except SocialError as e:
                say(f"{a.name}, post {tid}: {e}")
                if e.kind in ("reauth", "retry"):
                    break
                continue
            except Exception as e:  # noqa: BLE001
                say(f"{a.name}, post {tid}: unexpected answer ({type(e).__name__})")
                continue
            with session_scope() as db:
                t = db.get(PublicationTarget, tid)
                t.stats, t.stats_at = m, now()
                _put(db, PublicationStat, {"target_id": tid}, m)
    return n


def housekeeping(at: datetime) -> dict:
    """Called every minute; most of it runs a few times a day."""
    out: dict = {}
    with session_scope() as db:
        last = db.scalar(select(func.max(Job.created_at)).where(Job.kind == "social_stats"))
        active = db.scalar(select(func.count(SocialAccount.id)).where(SocialAccount.active.is_(True))) or 0
    if active and (last is None or at - utc(last) > timedelta(hours=6)):
        enqueue("social_stats")
        out["stats"] = "queued"
        engine.clean_public()
        ingest.clean()
        with session_scope() as db:
            old = [a.id for a in db.scalars(select(SocialAccount).where(SocialAccount.platform == "youtube")).all() if a.last_sync_at is None or at - utc(a.last_sync_at) > YT_KEEP]
            if old:
                for s in db.scalars(select(SocialAccountStat).where(SocialAccountStat.account_id.in_(old))).all():
                    db.delete(s)
                for t in db.scalars(select(PublicationTarget).where(PublicationTarget.account_id.in_(old), PublicationTarget.stats_at.is_not(None))).all():
                    for s in db.scalars(select(PublicationStat).where(PublicationStat.target_id == t.id)).all():
                        db.delete(s)
                    t.stats, t.stats_at = {}, None
            for a in db.scalars(select(SocialAccount).where(SocialAccount.active.is_(True), SocialAccount.reauth_required.is_(False))).all():
                left = engine.expiring(a)
                if left is not None and left <= 7:
                    engine.notice(db, a.owner, "warn", f"The connection to {LABELS[a.platform]}, {a.name} ends in {max(0, left)} days. Connect it again to keep scheduled posts running.", "/accounts", f"expiring-{a.id}")
            for x in db.scalars(select(SocialNotice).where(SocialNotice.at < at - timedelta(days=60))).all():
                db.delete(x)
    from . import manager

    out["reports"] = manager.weekly(at)
    return out


# ------------------------------------------------------------------ reading
def posts(db: Session, ids: set[int], since: datetime, until: datetime | None = None) -> list[dict]:
    """Published posts on these accounts, including reels posted from the series calendar."""
    accounts = {a.id: a for a in db.scalars(select(SocialAccount).where(SocialAccount.id.in_(ids))).all()}
    out = []
    q = select(PublicationTarget).where(PublicationTarget.account_id.in_(ids), PublicationTarget.status == "published", PublicationTarget.published_at >= since)
    for t in db.scalars(q.where(PublicationTarget.published_at <= until) if until else q).all():
        a = accounts[t.account_id]
        out.append({"id": f"t{t.id}", "publication_id": t.publication_id, "link": f"/publish/{t.publication_id}", "title": t.fields.get("title") or t.publication.title, "platform": a.platform, "account_id": a.id, "account": a.label or a.name, "format": t.format,
                    "permalink": t.permalink, "published_at": utc(t.published_at), "metrics": t.stats or {}, "updated_at": utc(t.stats_at)})
    by_ig = {a.ig_id: a for a in accounts.values() if a.ig_id}
    if by_ig:
        q = select(PublishJob).where(PublishJob.account_id.in_(by_ig), PublishJob.status == "published", PublishJob.published_at >= since)
        for j in db.scalars(q.where(PublishJob.published_at <= until) if until else q).all():
            a, r = by_ig[j.account_id], db.get(Reel, j.reel_id)
            mi = db.scalar(select(MediaInsight).where(MediaInsight.publish_job_id == j.id).order_by(MediaInsight.id.desc()).limit(1))
            m = dict(mi.metrics) if mi else {}
            w = m.get("ig_reels_avg_watch_time")
            out.append({"id": f"p{j.id}", "publication_id": None, "link": f"/reels/{j.reel_id}", "title": r.title, "platform": "instagram", "account_id": a.id, "account": a.label or a.name, "format": "reel", "permalink": j.permalink, "published_at": utc(j.published_at),
                        "metrics": {"views": m.get("views"), "reach": m.get("reach"), "likes": m.get("likes"), "comments": m.get("comments"), "shares": m.get("shares"), "saves": m.get("saved"), "engagement": m.get("total_interactions"),
                                    "average_watch_seconds": round(w / 1000, 1) if w else None} if m else {}, "updated_at": utc(mi.fetched_at) if mi else None})
    return sorted(out, key=lambda x: x["published_at"], reverse=True)


def series(db: Session, a: SocialAccount, since: datetime, until: datetime | None = None) -> list[dict]:
    q = select(SocialAccountStat).where(SocialAccountStat.account_id == a.id, SocialAccountStat.day >= today(since)).order_by(SocialAccountStat.day)
    return [{"day": s.day, **s.metrics} for s in db.scalars(q.where(SocialAccountStat.day <= today(until)) if until else q).all()]


def overview(db: Session, ids: set[int], since: datetime, until: datetime | None = None) -> dict:
    rows, accounts = posts(db, ids, since, until), []
    for a in db.scalars(select(SocialAccount).where(SocialAccount.id.in_(ids)).order_by(SocialAccount.platform, SocialAccount.id)).all():
        mine, s = [r for r in rows if r["account_id"] == a.id], series(db, a, since, until)
        counted = [r for r in mine if r["metrics"]]
        total = {k: (sum(v) if (v := [r["metrics"][k] for r in counted if r["metrics"].get(k) is not None]) else None) for k in METRICS[a.platform] if k not in ("average_watch_seconds", "click_rate")}
        have = [x["followers"] for x in s if x.get("followers") is not None]
        accounts.append({"id": a.id, "platform": a.platform, "name": a.label or a.name, "avatar_url": a.avatar_url, "active": a.active, "followers": (a.stats or {}).get("followers"), "growth": have[-1] - have[0] if len(have) > 1 else None, "growth_days": len(have),
                         "series": s, "posts": len(mine), "counted": len(counted), "totals": total, "latest": s[-1] if s else {}, "updated_at": utc(a.last_sync_at), "error": a.last_error})
    formats = {}
    for r in rows:
        if r["metrics"].get("views") is not None:
            formats.setdefault((r["platform"], r["format"]), []).append(r["metrics"]["views"])
    return {"accounts": accounts, "posts": rows, "formats": [{"platform": p, "format": f, "label": FORMATS[f], "posts": len(v), "average_views": round(sum(v) / len(v))} for (p, f), v in sorted(formats.items())], "metrics": METRICS}
