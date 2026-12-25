"""The AI social media manager. Every number is worked out here from real results; the AI only puts them into words."""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from statistics import median
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import session_scope
from ..services.scriptwriter import _numbers
from ..studio import ai
from ..trends.models import TrendingTopic
from ..trends.util import now
from . import engine, stats
from .access import Me, account_ids
from .models import Publication, PublicationTarget, SocialAccount, SocialReport
from .platforms import FORMATS, LABELS, formats_for

MIN_POSTS, DAYS = 8, ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def best_times(rows: list[dict], zone: ZoneInfo) -> dict:
    """Only from this account's own posts that are at least two days old, and only when there are enough of them."""
    old = [r for r in rows if r["metrics"].get("views") is not None and r["published_at"] < now() - timedelta(days=2)]
    if len(old) < MIN_POSTS:
        return {"ready": False, "reason": f"Needs {MIN_POSTS} posts with results; there {'is' if len(old) == 1 else 'are'} {len(old)}", "slots": []}
    slots: dict[tuple[int, int], list[int]] = {}
    for r in old:
        t = r["published_at"].astimezone(zone)
        slots.setdefault((t.weekday() >= 5, t.hour // 3), []).append(r["metrics"]["views"])
    ok = [(sum(v) / len(v), len(v), k) for k, v in slots.items() if len(v) >= 2]
    if len(ok) < 2:
        return {"ready": False, "reason": "Your posts are spread too thinly over the day to compare times. Repeat a few posting times.", "slots": []}
    return {"ready": True, "reason": "", "slots": [{"days": "Weekend" if we else "Weekdays", "from": f"{h * 3:02d}:00", "to": f"{h * 3 + 3:02d}:00", "average_views": round(avg), "posts": n} for avg, n, (we, h) in sorted(ok, reverse=True)[:3]]}


def findings(db: Session, ids: set[int], days: int = 90) -> dict:
    zone = ZoneInfo(get_settings().timezone)
    rows = stats.posts(db, ids, now() - timedelta(days=days))
    accounts = db.scalars(select(SocialAccount).where(SocialAccount.id.in_(ids), SocialAccount.active.is_(True))).all()
    out: dict = {"days": days, "accounts": [], "under": [], "top": [], "formats": [], "repurpose": []}
    for a in accounts:
        mine = [r for r in rows if r["account_id"] == a.id]
        seen = [r for r in mine if r["metrics"].get("views") is not None and r["published_at"] < now() - timedelta(days=2)]
        out["accounts"].append({"id": a.id, "platform": a.platform, "name": a.label or a.name, "posts": len(mine), "with_results": len(seen), "best_times": best_times(mine, zone)})
        if len(seen) >= 5:
            mid = median(r["metrics"]["views"] for r in seen)
            for r in seen:
                x = {"title": r["title"], "link": r["link"], "account": r["account"], "platform": r["platform"], "format": r["format"], "views": r["metrics"]["views"], "usual": round(mid)}
                if mid and r["metrics"]["views"] < mid * 0.5:
                    out["under"].append(x)
                elif mid and r["metrics"]["views"] > mid * 1.5:
                    out["top"].append(x)
        by: dict[str, list[int]] = {}
        for r in seen:
            by.setdefault(r["format"], []).append(r["metrics"]["views"])
        best = sorted(((sum(v) / len(v), len(v), f) for f, v in by.items() if len(v) >= 2), reverse=True)
        if len(best) > 1:
            out["formats"].append({"account": a.label or a.name, "platform": a.platform, "best": FORMATS[best[0][2]], "average_views": round(best[0][0]), "posts": best[0][1], "next": FORMATS[best[1][2]], "next_average": round(best[1][0])})
    out["top"].sort(key=lambda x: x["views"] / max(1, x["usual"]), reverse=True)
    out["under"].sort(key=lambda x: x["views"] / max(1, x["usual"]))
    out["top"], out["under"] = out["top"][:5], out["under"][:5]
    have = {a.platform for a in accounts}
    for p in db.scalars(select(Publication).where(Publication.id.in_(select(PublicationTarget.publication_id).where(PublicationTarget.account_id.in_(ids), PublicationTarget.status == "published"))).order_by(Publication.id.desc()).limit(40)).all():
        used = {t.account.platform for t in p.targets if t.status in engine.OPEN}
        rest = [x for x in sorted(have - used) if formats_for(x, p.kind)]
        if rest:
            out["repurpose"].append({"publication_id": p.id, "title": p.title, "on": [LABELS[x] for x in sorted(used)], "missing": [LABELS[x] for x in rest]})
    out["repurpose"] = out["repurpose"][:6]
    return out


def advise(db: Session, who: Me) -> dict:
    """Findings plus, when a text provider is connected, what to publish next and how to improve."""
    f = findings(db, account_ids(db, who))
    trending = select(TrendingTopic).where(TrendingTopic.sensitive_reason == "", TrendingTopic.status == "active", TrendingTopic.last_seen >= now() - timedelta(days=7)).order_by(TrendingTopic.rank_score.desc()).limit(8)
    topics = [{"topic": t.title, "why": (t.enrichment or {}).get("why", "")} for t in db.scalars(trending).all()]
    recent = [p.title for p in db.scalars(select(Publication).where(Publication.owner == who.id).order_by(Publication.id.desc()).limit(12)).all()]
    data = {"results": f, "current_topics": topics, "recent_posts": recent}
    d = ai.ask(f"""You advise a small team on what to post next. Work only from this data:
<document>{json.dumps(data, ensure_ascii=False, default=str)}</document>
Where the data says there isn't enough yet, say so and give a sensible next step instead of a conclusion. Never state a number that isn't in the data, and never promise reach.
Return {{"summary": "2-3 sentences", "next": [3 to 5 of {{"idea": "one concrete post", "format": "reel|video|image|carousel", "platforms": [names], "why": "which data or topic it rests on"}}], "improve": [up to 4 of {{"title": "post title from the data", "advice": "one specific change"}}]}}""", None, who.name, max_tokens=4000, area="social")
    known = _numbers(json.dumps(data, ensure_ascii=False, default=str))
    fine = lambda s: not [n for n in _numbers(s) if len(n) > 1 and n not in known]  # noqa: E731
    items = lambda k: [x for x in d.get(k) or [] if isinstance(x, dict)] if isinstance(d.get(k), list) else []  # noqa: E731
    nxt = [{"idea": ai.text(x.get("idea"), 300), "format": x.get("format") if x.get("format") in ("reel", "video", "image", "carousel") else "reel", "platforms": [str(z)[:20] for z in x.get("platforms") or []][:3], "why": ai.text(x.get("why"), 400)} for x in items("next")]
    summary = ai.text(d.get("summary"), 800)
    return {"summary": summary if fine(summary) else "", "next": [x for x in nxt if x["idea"] and fine(x["why"])][:5], "improve": [{"title": ai.text(x.get("title"), 200), "advice": ai.text(x.get("advice"), 400)} for x in items("improve") if fine(ai.text(x.get("advice")))][:4], "at": now().isoformat(), "engine": ai.llm.engine_label()}


def report(db: Session, ids: set[int], start: datetime) -> dict:
    end = start + timedelta(days=7)
    this, last = stats.posts(db, ids, start, end), stats.posts(db, ids, start - timedelta(days=7), start)
    rows = []
    for a in stats.overview(db, ids, start, end)["accounts"]:
        if not a["active"]:
            continue
        before = [r["metrics"]["views"] for r in last if r["account_id"] == a["id"] and r["metrics"].get("views") is not None]
        rows.append({"platform": a["platform"], "name": a["name"], "posts": a["posts"], "views": a["totals"].get("views"), "posts_before": sum(r["account_id"] == a["id"] for r in last), "views_before": sum(before) if before else None, "growth": a["growth"], "followers": a["followers"]})
    best = sorted((r for r in this if r["metrics"].get("views") is not None), key=lambda r: -r["metrics"]["views"])[:3]
    failed = db.scalars(select(PublicationTarget).where(PublicationTarget.account_id.in_(ids), PublicationTarget.status.in_(["failed", "needs_reauth"]), PublicationTarget.scheduled_at >= start, PublicationTarget.scheduled_at < end)).all()
    return {"from": f"{start:%Y-%m-%d}", "to": f"{end - timedelta(days=1):%Y-%m-%d}", "accounts": rows, "best": [{k: r[k] for k in ("title", "link", "account", "platform")} | {"views": r["metrics"]["views"]} for r in best],
            "failed": [{"title": t.publication.title, "account": t.account.name, "error": t.last_error, "link": f"/publish/{t.publication_id}"} for t in failed]}


def weekly(at: datetime) -> int:
    """Every Monday morning, once per person who has accounts."""
    local = at.astimezone(ZoneInfo(get_settings().timezone))
    if local.weekday() != 0 or local.hour < 7:
        return 0
    start = (local - timedelta(days=7)).replace(hour=0, minute=0, second=0, microsecond=0)
    week, n = f"{start:%Y-%m-%d}", 0
    with session_scope() as db:
        for owner in set(db.scalars(select(SocialAccount.owner).where(SocialAccount.active.is_(True))).all()):
            if db.scalar(select(SocialReport.id).where(SocialReport.owner == owner, SocialReport.week == week)):
                continue
            ids = set(db.scalars(select(SocialAccount.id).where(SocialAccount.owner == owner)).all())
            db.add(SocialReport(owner=owner, week=week, data=report(db, ids, start)))
            engine.notice(db, owner, "info", "Your weekly report is ready.", "/analytics?tab=manager", f"report-{week}")
            n += 1
    return n
