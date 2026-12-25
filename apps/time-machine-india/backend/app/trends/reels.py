"""Trend to Reel: an episode with verified facts, produced by the studio's existing pipeline and approval rules."""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import session_scope
from ..jobs import enqueue
from ..models import Episode, Fact, FactStatus, Reel, Series
from ..services.scriptwriter import TREND_SERIES
from . import ai, collect, content
from .models import ContentIdea, ContentItem, TrendingTopic
from .util import audit, now, settings_row

MIN_FACTS = 4


class NotReady(ValueError):
    pass


def series(db: Session) -> Series:
    s = db.scalar(select(Series).where(Series.code == TREND_SERIES))
    if s is None:
        s = Series(code=TREND_SERIES, title="Trending Nostalgia", theme="What India is talking about today, and the memory behind it.", categories=[], color="#ff7a90")
        db.add(s)
        db.flush()
    return s


def create(db: Session, topic: TrendingTopic, fact_ids: list[str], language: str, actor: str, item: ContentItem | None = None) -> Reel:
    facts = [f for f in (db.get(Fact, i) for i in dict.fromkeys(fact_ids)) if f]
    bad = [f.title for f in facts if f.status != FactStatus.verified.value]
    if bad:
        raise NotReady(f"These facts aren't verified yet: {', '.join(bad)}")
    if not MIN_FACTS <= len(facts) <= 6:
        raise NotReady(f"A reel needs 4 to 6 verified facts about this topic; {len(facts)} selected. Suggest facts, check their sources and verify them first.")
    if language != "en" and not ai.available():
        raise NotReady("Hindi and Marathi reels need an AI provider: the built-in writer is English only.")
    if topic.sensitive_reason:
        raise NotReady(f"This topic is marked sensitive ({topic.sensitive_reason}). Clear the mark first if you are sure.")
    idea = db.scalar(select(ContentIdea).where(ContentIdea.topic_id == topic.id).order_by(ContentIdea.id.desc()).limit(1))
    s = series(db)
    number = (db.scalar(select(func.max(Episode.number)).where(Episode.series_id == s.id)) or 0) + 1
    brief = " ".join(x for x in [(item.body.get("hook") and f"Suggested hook: {item.body['hook']}.") if item else "", f"Angle: {idea.angle}" if idea else ""] if x)
    ep = Episode(series_id=s.id, number=number, title=topic.title[:200], brief=brief[:1000], focus_year=min(f.year for f in facts), year_from=min(f.year for f in facts),
                 year_to=max(f.year_end or f.year for f in facts), categories=sorted({f.category for f in facts}), fact_ids=[f.id for f in facts], language=language)
    db.add(ep)
    db.flush()
    reel = Reel(episode_id=ep.id, title=topic.title[:200], trend_topic_id=topic.id, predicted_score=topic.score)
    db.add(reel)
    db.flush()
    audit(db, actor, "reel_from_trend", f"reel {reel.id}", topic=topic.title, facts=ep.fact_ids, language=language)
    return reel


def automatic(say=lambda m: None) -> int | None:
    """Automatic mode: start the best reel that already has enough verified facts. It never verifies a fact itself, and
    the studio's approval and scheduling settings decide what happens after rendering."""
    with session_scope() as db:
        s = settings_row(db)
        if s.automation != "automatic":
            return None
        today = db.scalar(select(func.count(Reel.id)).where(Reel.trend_topic_id.is_not(None), Reel.created_at >= now() - timedelta(hours=24))) or 0
        if today >= s.auto_reels_per_day:
            say("automatic mode: today's reel limit is reached")
            return None
        used = set(db.scalars(select(Reel.trend_topic_id).where(Reel.trend_topic_id.is_not(None))).all())
        for t in db.scalars(collect.active_topics(db).where(TrendingTopic.sensitive_reason == "", TrendingTopic.rank_score >= s.min_score).order_by(TrendingTopic.rank_score.desc()).limit(50)).all():
            facts = content.topic_facts(db, t, 6)
            if t.id in used or len(facts) < MIN_FACTS:
                continue
            reel_id, title = create(db, t, [f.id for f in facts], s.language, "automatic mode").id, t.title
            break
        else:
            say("automatic mode: no strong topic has 4 verified facts yet")
            return None
    enqueue("generate_reel", reel_id=reel_id, from_stage="script")
    say(f"automatic mode: started reel {reel_id} ({title})")
    return reel_id
