"""Learn from published posts. This is arithmetic on your own Instagram results, not model training.

Until there are enough posts it says so, and changes nothing.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from statistics import mean
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Episode, Fact, PublishJob, PublishStatus, Reel
from ..services.insights import latest_by_job
from ..services.scheduler import policy
from . import taxonomy
from .models import TrendingTopic
from .util import now, utc

MIN_POSTS, MIN_GROUP, MAX_POINTS = 6, 3, 10
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
FROM_FACT = {v: k for k, v in reversed(list(taxonomy.FACT_CATEGORY.items()))}


def spaced(points: list[tuple[datetime, float]], hours: float = 6) -> list[float]:
    """Observations at least 6 hours apart (last one kept), so rapid refreshes don't look like a trend."""
    out: list[tuple[datetime, float]] = []
    for at, v in reversed(points):
        if not out or out[-1][0] - at >= timedelta(hours=hours):
            out.append((at, v))
    return [v for _, v in reversed(out)]


def rows(db: Session) -> list[dict]:
    """One row per published reel that has real insights."""
    latest, out, tz = latest_by_job(db), [], ZoneInfo(policy(db).timezone)
    for pj in db.scalars(select(PublishJob).where(PublishJob.status == PublishStatus.published.value)).all():
        m = latest.get(pj.id) or {}
        reel = db.get(Reel, pj.reel_id)
        reach = m.get("reach") or 0
        if not reach or not pj.published_at or reel is None:
            continue
        topic = db.get(TrendingTopic, reel.trend_topic_id) if reel.trend_topic_id else None
        facts = [f for f in (db.get(Fact, i) for i in reel.fact_ids or []) if f]
        cats = [topic.category] if topic else sorted({FROM_FACT.get(f.category, "other") for f in facts})
        scenes = (reel.script or {}).get("scenes") or [{}]
        watch = m.get("ig_reels_avg_watch_time")
        at = utc(pj.published_at).astimezone(tz)
        out.append({"reel_id": reel.id, "title": reel.title, "hook": scenes[0].get("narration", ""), "categories": cats, "language": db.get(Episode, reel.episode_id).language,
                    "weekday": at.weekday(), "hour": at.hour, "published_at": at.isoformat(), "predicted": reel.predicted_score,
                    "views": m.get("views") or 0, "reach": reach, "shares": m.get("shares") or 0, "saves": m.get("saved") or 0, "comments": m.get("comments") or 0,
                    "engagement_pct": round(100 * sum(m.get(k) or 0 for k in ("likes", "comments", "shares", "saved")) / reach, 2),
                    "share_pct": round(100 * (m.get("shares") or 0) / reach, 2), "save_pct": round(100 * (m.get("saved") or 0) / reach, 2),
                    "avg_watch_s": round(watch / 1000, 1) if watch else None,
                    "watched_pct": round(min(100, watch / 10 / reel.duration_s), 1) if watch and reel.duration_s else None})
    return out


def adjustments(db: Session) -> dict[str, dict]:
    """Points added to a category's trend score: up to 10 either way, from its engagement against your average."""
    data = rows(db)
    if len(data) < MIN_POSTS:
        return {}
    overall, groups = mean(r["engagement_pct"] for r in data), defaultdict(list)
    for r in data:
        for c in r["categories"]:
            groups[c].append(r["engagement_pct"])
    if not overall:
        return {}
    return {c: {"points": round(max(-MAX_POINTS, min(MAX_POINTS, 20 * (mean(v) / overall - 1))), 1), "posts": len(v), "engagement_pct": round(mean(v), 2)}
            for c, v in groups.items() if len(v) >= MIN_GROUP}


def _rank(values: list[float]) -> list[float]:
    order, out, i = sorted(range(len(values)), key=lambda k: values[k]), [0.0] * len(values), 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            out[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return out


def rank_correlation(a: list[float], b: list[float]) -> float | None:
    if len(a) < 5:
        return None
    ra, rb = _rank(a), _rank(b)
    ma, mb = mean(ra), mean(rb)
    top = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    bot = (sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb)) ** 0.5
    return round(top / bot, 2) if bot else None


def publishing_window(db: Session, data: list[dict] | None = None) -> dict:
    data = rows(db) if data is None else data
    groups = defaultdict(list)
    for r in data:
        groups[(r["weekday"], r["hour"] // 3 * 3)].append(r["engagement_pct"])
    good = {k: v for k, v in groups.items() if len(v) >= 2}
    if len(data) >= MIN_POSTS and good:
        (day, hour), v = max(good.items(), key=lambda kv: (mean(kv[1]), len(kv[1])))
        return {"text": f"{DAYS[day]}, {hour:02d}:00-{hour + 3:02d}:00", "basis": "measured", "weekday": day, "time": f"{hour + 1:02d}:00",
                "note": f"Best of your own {len(data)} posts ({mean(v):.1f}% engagement over {len(v)} posts)"}
    return {"text": "Any evening, 19:00-21:00", "basis": "default", "weekday": None, "time": "19:30",
            "note": f"A common starting point, not a measurement. Your own best time appears after {MIN_POSTS} posts with insights ({len(data)} so far)."}


def summary(db: Session) -> dict:
    data = rows(db)
    def group(key):
        g = defaultdict(list)
        for r in data:
            for k in (r[key] if isinstance(r[key], list) else [r[key]]):
                g[k].append(r)
        return sorted(({"key": taxonomy.label(k) if key == "categories" else str(k), "posts": len(v), "engagement_pct": round(mean(x["engagement_pct"] for x in v), 2),
                        "share_pct": round(mean(x["share_pct"] for x in v), 2), "save_pct": round(mean(x["save_pct"] for x in v), 2)} for k, v in g.items()),
                      key=lambda x: -x["engagement_pct"])
    paired = [r for r in data if r["predicted"] is not None]
    corr = rank_correlation([r["predicted"] for r in paired], [r["engagement_pct"] for r in paired])
    best = lambda k: sorted((r for r in data if r[k] is not None), key=lambda r: -r[k])[:5]  # noqa: E731
    return {"posts": len(data), "needed": MIN_POSTS, "ready": len(data) >= MIN_POSTS, "by_category": group("categories"), "by_language": group("language"),
            "best_hooks": best("engagement_pct"), "most_shared": best("share_pct"), "most_saved": best("save_pct"), "best_watched": best("watched_pct"),
            "window": publishing_window(db, data), "adjustments": {taxonomy.label(k): v for k, v in adjustments(db).items()},
            "prediction": {"pairs": paired, "rank_correlation": corr,
                           "note": "How well the trend score ordered your posts by engagement: 1 is perfect, 0 is no relation." if corr is not None
                           else f"Needs 5 published reels that came from a trend ({len(paired)} so far)."},
            "generated_at": now().isoformat(),
            "method": "Averages of your own Instagram Insights. They nudge category ranking by at most 10 points; no AI model is trained. "
                      "Instagram reports follower growth for the account, not per post, so it isn't credited to a topic."}
