"""Public business and creator profiles through Meta's business_discovery. Personal or private accounts can't be read."""
from __future__ import annotations

import re
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from statistics import mean
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import session_scope
from ..services import instagram as ig
from . import collect, taxonomy
from .models import CompetitorPost, CompetitorProfile, TrendingTopic
from .sources import SourceError, instagram
from .util import http_client, log, now, utc

FIELDS = "business_discovery.username({u}){{username,name,followers_count,media_count,media.limit(30){{id,caption,like_count,comments_count,media_type,media_product_type,timestamp,permalink}}}}"


def refresh(http: httpx.Client | None = None, only: int | None = None, say=lambda m: None) -> int:
    http, done, t0 = http or http_client(), 0, time.monotonic()
    with session_scope() as db:
        q = select(CompetitorProfile).where(CompetitorProfile.active.is_(True))
        profiles = db.scalars(q.where(CompetitorProfile.id == only) if only else q).all()
        if not profiles:
            return 0
        try:
            user_id, api = instagram.client(db, http)
        except SourceError as e:
            for p in profiles:
                p.last_error = str(e)
            log("instagram", "competitors", "error", message=str(e))
            return 0
        for p in profiles:
            p.last_checked_at = now()
            try:
                d = api._get(user_id, fields=FIELDS.format(u=p.username))["business_discovery"]
            except ig.IGError as e:
                p.last_error = instagram.explain(e)
                if ig.is_permission_error(e) or ig.is_token_error(e):
                    log("instagram", "competitors", "error", units=1, message=p.last_error)
                    break
                continue
            p.name, p.followers_count, p.media_count, p.last_error = d.get("name", ""), d.get("followers_count"), d.get("media_count"), ""
            for m in (d.get("media") or {}).get("data", []):
                row = db.scalar(select(CompetitorPost).where(CompetitorPost.media_id == str(m["id"]))) or CompetitorPost(profile_id=p.id, media_id=str(m["id"]))
                row.caption, row.like_count, row.comments_count = m.get("caption") or "", m.get("like_count"), m.get("comments_count")
                row.media_type = "REEL" if m.get("media_product_type") == "REELS" else m.get("media_type", "")
                row.permalink, row.fetched_at = m.get("permalink", ""), now()
                row.posted_at = datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z") if m.get("timestamp") else None
                db.add(row)
            done += 1
    log("instagram", "competitors", "ok", units=len(profiles), items=done, ms=int(1000 * (time.monotonic() - t0)))
    say(f"competitors: {done} updated")
    return done


def analyse(db: Session, p: CompetitorProfile) -> dict:
    posts = db.scalars(select(CompetitorPost).where(CompetitorPost.profile_id == p.id).order_by(CompetitorPost.posted_at.desc()).limit(60)).all()
    out = {"id": p.id, "username": p.username, "name": p.name, "note": p.note, "active": p.active, "followers_count": p.followers_count, "media_count": p.media_count,
           "last_checked_at": p.last_checked_at and utc(p.last_checked_at).isoformat(), "last_error": p.last_error, "posts_read": len(posts)}
    dated = [utc(x.posted_at) for x in posts if x.posted_at]
    if not posts:
        return out
    inter = [(x.like_count or 0) + (x.comments_count or 0) for x in posts]
    formats, cats = defaultdict(list), Counter()
    for x, n in zip(posts, inter):
        formats[x.media_type].append(n)
        cats[taxonomy.classify(x.caption[:300])["category"]] += 1
    span = max((dated[0] - dated[-1]).days, 1) if len(dated) > 1 else None
    ist = ZoneInfo("Asia/Kolkata")
    hours = Counter(d.astimezone(ist).hour // 3 * 3 for d in dated)
    out.update(posts_per_week=round(7 * (len(dated) - 1) / span, 1) if span else None, avg_interactions=round(mean(inter)),
               engagement_pct=round(100 * mean(inter) / p.followers_count, 2) if p.followers_count else None,
               formats=[{"format": k, "posts": len(v), "avg_interactions": round(mean(v))} for k, v in sorted(formats.items(), key=lambda kv: -mean(kv[1]))],
               categories=[{"category": taxonomy.label(k), "posts": n} for k, n in cats.most_common(6)],
               hashtags=Counter(t.lower() for x in posts for t in set(re.findall(r"#([\w\u0900-\u097F]+)", x.caption))).most_common(12),
               usual_hours=[f"{h:02d}:00-{h + 3:02d}:00" for h, _ in hours.most_common(2)],
               top=[{"permalink": x.permalink, "caption": x.caption[:140], "interactions": n, "type": x.media_type} for x, n in sorted(zip(posts, inter), key=lambda z: -z[1])[:5]])
    return out


def gaps(db: Session, limit: int = 10) -> list[dict]:
    """Strong topics that no tracked competitor has mentioned in 60 days."""
    captions = [c for c in db.scalars(select(CompetitorPost.caption).where(CompetitorPost.posted_at >= now() - timedelta(days=60))).all() if c]
    if not captions:
        return []
    top = db.scalars(collect.active_topics(db).where(TrendingTopic.sensitive_reason == "", TrendingTopic.category != "other", TrendingTopic.kind != "video").order_by(TrendingTopic.rank_score.desc()).limit(60)).all()
    return [{"id": t.id, "title": t.title, "score": t.score, "category": taxonomy.label(t.category)} for t in top if not any(collect._mentions(t.title, c) for c in captions)][:limit]
