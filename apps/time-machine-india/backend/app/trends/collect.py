"""Collect signals, merge them into topics, keep the measured history, and rescore."""
from __future__ import annotations

import json
import re
import time
from datetime import timedelta
from pathlib import Path

import httpx
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import session_scope
from ..models import Episode, Reel
from . import learning, scoring, taxonomy
from .models import (CompetitorPost, ContentItem, ResearchLog, TrackedHashtag, TrendingTopic, TrendMetric, TrendScore, TrendSource, WatchTerm)
from .sources import Signal, SourceError, news, registry
from .util import http_client, log, now, settings_row, utc

ACTIVE_DAYS = 7
DEFAULT_TAGS = ["90skids", "nostalgia", "indiannostalgia", "bollywoodnostalgia", "mumbaimemories", "90sbollywood", "oldisgold", "marathi"]


def ensure_defaults(db: Session) -> None:
    row = settings_row(db)
    if row.seeded:
        return
    for term, title, category, era in json.loads((Path(__file__).parent / "watchlist.json").read_text()):
        if not db.scalar(select(WatchTerm).where(WatchTerm.project == "en.wikipedia", WatchTerm.wiki_title == title)):
            db.add(WatchTerm(term=term, wiki_title=title, category=category, era=era))
    for t in DEFAULT_TAGS:
        if not db.scalar(select(TrackedHashtag).where(TrackedHashtag.tag == t)):
            db.add(TrackedHashtag(tag=t))
    row.seeded = True
    db.flush()


def last_success(db: Session, key: str):
    return utc(db.scalar(select(func.max(ResearchLog.at)).where(ResearchLog.source == key, ResearchLog.action == "fetch", ResearchLog.status == "ok")))


def last_attempt(db: Session, key: str):
    return utc(db.scalar(select(func.max(ResearchLog.at)).where(ResearchLog.source == key, ResearchLog.action == "fetch")))


# ------------------------------------------------------------------ store
def upsert(db: Session, sig: Signal, seen=None) -> TrendingTopic:
    seen = seen or now()
    key = taxonomy.normalise(sig.title)
    topic = db.scalar(select(TrendingTopic).where(TrendingTopic.key == key))
    c = taxonomy.classify(sig.title, sig.context)
    if topic is None:
        topic = TrendingTopic(key=key, title=sig.title[:200], kind=sig.kind, category=sig.category or c["category"], era=sig.era or c["era"], first_seen=seen,
                              nostalgia=c["nostalgia"] if sig.nostalgia is None else sig.nostalgia, sensitive_reason=c["sensitive_reason"], geos=[], platforms=[],
                              enrichment={})
        db.add(topic)
    elif sig.nostalgia and not topic.nostalgia:
        topic.nostalgia, topic.category, topic.era = True, sig.category or topic.category, sig.era or topic.era
    if c["sensitive_reason"] and not topic.sensitive_reason:
        topic.sensitive_reason = c["sensitive_reason"]
    topic.last_seen = seen
    topic.geos = sorted({*topic.geos, sig.geo})
    topic.platforms = sorted({*topic.platforms, sig.source})
    db.flush()
    items = [dict(external_id=sig.external_id, url=sig.url, title=sig.evidence_title, publisher=sig.publisher, data=sig.data)]
    items += [dict(external_id=("news:" + m["url"])[:200], url=m["url"], title=m.get("title", ""), publisher=m.get("publisher", ""), data={"news": True}) for m in sig.more_sources[:5]]
    for it in items:
        row = db.scalar(select(TrendSource).where(TrendSource.topic_id == topic.id, TrendSource.source == sig.source, TrendSource.external_id == it["external_id"]))
        if row is None:
            db.add(TrendSource(topic_id=topic.id, source=sig.source, geo=sig.geo, first_seen=seen, last_seen=seen, **it))
        else:
            row.last_seen, row.data, row.title = seen, it["data"], it["title"]
    for metric, value, at in sig.metrics:
        row = db.scalar(select(TrendMetric).where(TrendMetric.topic_id == topic.id, TrendMetric.source == sig.source, TrendMetric.metric == metric,
                                                  TrendMetric.geo == sig.geo, TrendMetric.observed_at == at))
        if row is None:
            db.add(TrendMetric(topic_id=topic.id, source=sig.source, metric=metric, geo=sig.geo, value=value, observed_at=at))
        else:
            row.value = value
    db.flush()
    return topic


def run_sources(only: list[str] | None = None, force: bool = False, http: httpx.Client | None = None, say=lambda m: None) -> dict:
    """One failing source never stops the others; every outcome is logged."""
    http = http or http_client()
    result = {}
    with session_scope() as db:
        ensure_defaults(db)
    for key, mod in registry().items():
        if only and key not in only:
            continue
        with session_scope() as db:
            tried = last_attempt(db, key)
        if not force and tried and now() - tried < timedelta(minutes=mod.INFO.every_minutes):
            result[key] = "fresh"
            continue
        if not mod.configured():
            result[key] = "not configured"
            continue
        t0, units = time.monotonic(), 0
        try:
            with session_scope() as db:
                signals, units = mod.fetch(http, db)
                for sig in signals:
                    upsert(db, sig)
            log(key, "fetch", "ok", units=units, items=len(signals), ms=int(1000 * (time.monotonic() - t0)))
            result[key] = f"{len(signals)} signals"
        except (SourceError, httpx.HTTPError, ValueError, KeyError, TypeError) as e:
            msg = str(e) if isinstance(e, SourceError) else f"Unexpected answer or network problem ({type(e).__name__})"
            log(key, "fetch", "error", units=units, message=msg, ms=int(1000 * (time.monotonic() - t0)))
            result[key] = f"error: {msg}"
        say(f"{key}: {result[key]}")
    return result


# ------------------------------------------------------------------ score
def _mentions(title: str, text: str) -> bool:
    words = [w for w in taxonomy.normalise(title).split() if len(w) > 2]
    hay = f" {taxonomy.normalise_long(text)} "
    return bool(words) and all(f" {w} " in hay for w in words)


class Context:
    """Texts that many topics are compared with, loaded once per run."""

    def __init__(self, db: Session):
        self.own = [(r.trend_topic_id, f"{r.title} {e}") for r, e in db.execute(select(Reel, Episode.title).join(Episode, Reel.episode_id == Episode.id)).all()]
        since = now() - timedelta(days=60)
        self.competitors = [c for c in db.scalars(select(CompetitorPost.caption).where(CompetitorPost.posted_at >= since)).all() if c]
        self.adjust = learning.adjustments(db)
        self.items = dict(db.execute(select(ContentItem.topic_id, func.count(ContentItem.id)).where(ContentItem.status == "approved").group_by(ContentItem.topic_id)).all())


def build_inputs(db: Session, topic: TrendingTopic, ctx: Context) -> dict:
    latest, growth, series = {}, {}, {}
    for m in db.scalars(select(TrendMetric).where(TrendMetric.topic_id == topic.id).order_by(TrendMetric.observed_at)).all():
        series.setdefault((m.source, m.metric, m.geo), []).append(m)
    news_7d = None
    for (src, metric, _), rows in series.items():
        if src == "news":
            if now() - utc(rows[-1].observed_at) < timedelta(days=3):
                news_7d = int(rows[-1].value)
            continue
        if src == "youtube" or now() - utc(rows[-1].observed_at) > timedelta(days=ACTIVE_DAYS):
            continue
        k = f"{src}:{metric}"
        latest[k] = max(latest.get(k, 0), rows[-1].value)
        ratio = scoring.growth_ratio(learning.spaced([(utc(r.observed_at), r.value) for r in rows]))
        if ratio is not None:
            growth[k] = round(max(growth.get(k, 0), ratio), 4)
    _, rel, share, _ = taxonomy.CATEGORIES.get(topic.category, taxonomy.CATEGORIES["other"])
    if any(g.startswith("IN-MH") or g == "LANG-MR" for g in topic.geos):
        rel = min(100, rel + 5)
    ai = topic.enrichment or {}
    def estimate(name, rule):
        v = ai.get(name)
        return {"value": v, "basis": "ai_estimate"} if isinstance(v, (int, float)) else {"value": rule, "basis": "rule"}
    return {"latest": latest, "growth": growth, "news_7d": news_7d, "relevance": estimate("relevance", rel), "shareability": estimate("shareability", share),
            "own_items": sum(1 for tid, text in ctx.own if tid == topic.id or _mentions(topic.title, text)) + ctx.items.get(topic.id, 0),
            "competitor_posts": sum(1 for c in ctx.competitors if _mentions(topic.title, c)), "sensitive": bool(topic.sensitive_reason)}


def rescore(db: Session, topic: TrendingTopic, ctx: Context | None = None) -> TrendScore:
    ctx = ctx or Context(db)
    inputs = build_inputs(db, topic, ctx)
    res = scoring.score(inputs)
    adj = 0.0 if topic.sensitive_reason else ctx.adjust.get(topic.category, {}).get("points", 0.0)
    last = db.scalar(select(TrendScore).where(TrendScore.topic_id == topic.id).order_by(TrendScore.id.desc()).limit(1))
    if last is None or last.inputs != inputs or last.adjustment != adj or last.version != res["version"]:
        last = TrendScore(topic_id=topic.id, version=res["version"], total=res["total"], adjustment=adj, inputs=inputs, parts=res["parts"], measured_share=res["measured_share"])
        db.add(last)
    else:
        last.computed_at = now()
    topic.score, topic.rank_score = res["total"], round(min(100.0, max(0.0, res["total"] + adj)), 1)
    db.flush()
    return last


def active_topics(db: Session, days: int = ACTIVE_DAYS):
    return select(TrendingTopic).where(TrendingTopic.status == "active", TrendingTopic.last_seen >= now() - timedelta(days=days))


def rescore_all() -> int:
    with session_scope() as db:
        ctx, n = Context(db), 0
        for t in db.scalars(active_topics(db)).all():
            rescore(db, t, ctx)
            n += 1
        return n


def check_news(http: httpx.Client | None = None, say=lambda m: None) -> int:
    """Coverage for the strongest topics not checked in the last 3 days."""
    http, done, limit = http or http_client(), 0, get_settings().trends_news_checks_per_run
    with session_scope() as db:
        fresh = set(db.scalars(select(TrendMetric.topic_id).where(TrendMetric.source == "news", TrendMetric.observed_at >= now() - timedelta(days=3))).all())
        ids = [(t.id, re.sub(r"\s*\(.*?\)|:.*$", "", t.title).lstrip("#")) for t in db.scalars(active_topics(db).where(TrendingTopic.kind != "video", TrendingTopic.sensitive_reason == "")
               .order_by(TrendingTopic.rank_score.desc()).limit(40)).all() if t.id not in fresh][:limit]
    for i, (tid, title) in enumerate(ids):
        if i:
            time.sleep(news.PAUSE)
        try:
            count, arts = news.coverage(http, title)
        except (SourceError, httpx.HTTPError) as e:
            log("news", "coverage", "error", units=1, message=f"{title}: {e if isinstance(e, SourceError) else type(e).__name__}")
            if "slow down" in str(e):
                break
            continue
        with session_scope() as db:
            db.add(TrendMetric(topic_id=tid, source="news", metric="articles_7d", geo="IN", value=count, observed_at=now()))
            for a in arts:
                ext = a["url"][:200]
                if not db.scalar(select(TrendSource).where(TrendSource.topic_id == tid, TrendSource.source == "news", TrendSource.external_id == ext)):
                    db.add(TrendSource(topic_id=tid, source="news", external_id=ext, url=a["url"], title=a["title"], publisher=a["publisher"], data={"news": True}))
        done += 1
    if done:
        log("news", "coverage", "ok", units=done, items=done)
    say(f"news: checked {done} topics")
    return done


def purge() -> dict:
    """YouTube data goes after 30 days (their policy); other raw history after 180; old scores and logs too."""
    with session_scope() as db:
        yt, old = now() - timedelta(days=29), now() - timedelta(days=180)
        n = db.execute(delete(TrendMetric).where(TrendMetric.source == "youtube", TrendMetric.observed_at < yt)).rowcount
        n += db.execute(delete(TrendSource).where(TrendSource.source == "youtube", TrendSource.last_seen < yt)).rowcount
        for t in db.scalars(select(TrendingTopic).where(TrendingTopic.kind == "video", TrendingTopic.last_seen < yt)).all():
            used = db.scalar(select(func.count(ContentItem.id)).where(ContentItem.topic_id == t.id)) or db.scalar(select(func.count(Reel.id)).where(Reel.trend_topic_id == t.id))
            if not used:
                db.delete(t)
                n += 1
        for model, col in ((TrendMetric, TrendMetric.observed_at), (TrendScore, TrendScore.computed_at), (ResearchLog, ResearchLog.at)):
            n += db.execute(delete(model).where(col < old)).rowcount
        return {"removed": n}
