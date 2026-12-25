"""Trend tables. Scripts, renders, the publishing queue and post analytics stay in the existing tables
(reels, assets, publish_jobs, media_insights); nothing is duplicated here."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base
from ..models import utcnow

TS = DateTime(timezone=True)


class TrendingTopic(Base):
    __tablename__ = "trending_topics"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(200), unique=True)  # normalised title
    title: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(20), default="search")  # search|reading|nostalgia|anniversary|hashtag|video|social|manual
    category: Mapped[str] = mapped_column(String(40), default="other", index=True)
    nostalgia: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    era: Mapped[str] = mapped_column(String(20), default="")
    geos: Mapped[list] = mapped_column(JSON, default=list)  # IN, IN-MH, IN-MH-MUMBAI, LANG-MR
    platforms: Mapped[list] = mapped_column(JSON, default=list)
    sensitive_reason: Mapped[str] = mapped_column(String(120), default="")
    status: Mapped[str] = mapped_column(String(16), default="active", index=True)  # active|dismissed
    enrichment: Mapped[dict] = mapped_column(JSON, default=dict)  # AI estimates, always labelled as such
    score: Mapped[float] = mapped_column(Float, default=0.0, index=True)
    rank_score: Mapped[float] = mapped_column(Float, default=0.0, index=True)  # score + learned adjustment
    first_seen: Mapped[datetime] = mapped_column(TS, default=utcnow)
    last_seen: Mapped[datetime] = mapped_column(TS, default=utcnow, index=True)


class TrendSource(Base):
    """Where a trend was seen: one row per topic and external item, for attribution."""
    __tablename__ = "trend_sources"
    __table_args__ = (UniqueConstraint("topic_id", "source", "external_id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    topic_id: Mapped[int] = mapped_column(ForeignKey("trending_topics.id", ondelete="CASCADE"), index=True)
    source: Mapped[str] = mapped_column(String(24), index=True)
    external_id: Mapped[str] = mapped_column(String(200))
    url: Mapped[str] = mapped_column(Text, default="")
    title: Mapped[str] = mapped_column(Text, default="")
    publisher: Mapped[str] = mapped_column(String(160), default="")
    geo: Mapped[str] = mapped_column(String(20), default="IN")
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    first_seen: Mapped[datetime] = mapped_column(TS, default=utcnow)
    last_seen: Mapped[datetime] = mapped_column(TS, default=utcnow, index=True)


class TrendMetric(Base):
    """Measured numbers only, exactly as a source reported them."""
    __tablename__ = "trend_metrics"
    __table_args__ = (UniqueConstraint("topic_id", "source", "metric", "geo", "observed_at"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    topic_id: Mapped[int] = mapped_column(ForeignKey("trending_topics.id", ondelete="CASCADE"), index=True)
    source: Mapped[str] = mapped_column(String(24))
    metric: Mapped[str] = mapped_column(String(40))
    geo: Mapped[str] = mapped_column(String(20), default="IN")
    value: Mapped[float] = mapped_column(Float)
    observed_at: Mapped[datetime] = mapped_column(TS, index=True)


class TrendScore(Base):
    __tablename__ = "trend_scores"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    topic_id: Mapped[int] = mapped_column(ForeignKey("trending_topics.id", ondelete="CASCADE"), index=True)
    version: Mapped[str] = mapped_column(String(12))
    total: Mapped[float] = mapped_column(Float)
    adjustment: Mapped[float] = mapped_column(Float, default=0.0)
    inputs: Mapped[dict] = mapped_column(JSON, default=dict)  # enough to recompute the score exactly
    parts: Mapped[list] = mapped_column(JSON, default=list)
    measured_share: Mapped[int] = mapped_column(Integer, default=0)
    computed_at: Mapped[datetime] = mapped_column(TS, default=utcnow)


class ContentIdea(Base):
    """A content opportunity: why a topic is worth a post, and the angle."""
    __tablename__ = "content_ideas"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    topic_id: Mapped[int] = mapped_column(ForeignKey("trending_topics.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    angle: Mapped[str] = mapped_column(Text, default="")
    hook: Mapped[str] = mapped_column(Text, default="")
    caption: Mapped[str] = mapped_column(Text, default="")
    outline: Mapped[list] = mapped_column(JSON, default=list)
    hashtags: Mapped[list] = mapped_column(JSON, default=list)
    window: Mapped[dict] = mapped_column(JSON, default=dict)
    language: Mapped[str] = mapped_column(String(8), default="en")
    engine: Mapped[str] = mapped_column(String(60), default="rules")
    status: Mapped[str] = mapped_column(String(16), default="new", index=True)  # new|used|dismissed
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow)


class ContentItem(Base):
    """An editable draft in one format (reel, carousel, story, ...)."""
    __tablename__ = "content_items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    topic_id: Mapped[int] = mapped_column(ForeignKey("trending_topics.id", ondelete="CASCADE"), index=True)
    format: Mapped[str] = mapped_column(String(24), index=True)
    language: Mapped[str] = mapped_column(String(8), default="en")
    style: Mapped[str] = mapped_column(String(40), default="warm")
    body: Mapped[dict] = mapped_column(JSON, default=dict)
    warnings: Mapped[list] = mapped_column(JSON, default=list)
    asset_ids: Mapped[list] = mapped_column(JSON, default=list)
    engine: Mapped[str] = mapped_column(String(60), default="")
    status: Mapped[str] = mapped_column(String(16), default="draft", index=True)  # draft|approved|archived
    created_by: Mapped[str] = mapped_column(String(120), default="")
    approved_by: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(TS, default=utcnow, onupdate=utcnow)


class CompetitorProfile(Base):
    __tablename__ = "competitor_profiles"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(60), unique=True)
    note: Mapped[str] = mapped_column(Text, default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    name: Mapped[str] = mapped_column(String(200), default="")
    followers_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    media_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_checked_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow)


class CompetitorPost(Base):
    __tablename__ = "competitor_posts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("competitor_profiles.id", ondelete="CASCADE"), index=True)
    media_id: Mapped[str] = mapped_column(String(64), unique=True)
    caption: Mapped[str] = mapped_column(Text, default="")
    media_type: Mapped[str] = mapped_column(String(24), default="")
    like_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    comments_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    permalink: Mapped[str] = mapped_column(Text, default="")
    posted_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(TS, default=utcnow)


class TrackedHashtag(Base):
    __tablename__ = "tracked_hashtags"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tag: Mapped[str] = mapped_column(String(80), unique=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    ig_hashtag_id: Mapped[str] = mapped_column(String(64), default="")
    last_queried_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    stats: Mapped[dict] = mapped_column(JSON, default=dict)
    last_error: Mapped[str] = mapped_column(Text, default="")


class WatchTerm(Base):
    """A nostalgia subject whose daily Wikipedia readership is watched for spikes."""
    __tablename__ = "trend_watch_terms"
    __table_args__ = (UniqueConstraint("project", "wiki_title"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    term: Mapped[str] = mapped_column(String(160))
    wiki_title: Mapped[str] = mapped_column(String(200))
    project: Mapped[str] = mapped_column(String(40), default="en.wikipedia")
    category: Mapped[str] = mapped_column(String(40))
    era: Mapped[str] = mapped_column(String(20), default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_error: Mapped[str] = mapped_column(String(200), default="")


class ResearchSchedule(Base):
    __tablename__ = "research_schedules"
    key: Mapped[str] = mapped_column(String(24), primary_key=True)
    label: Mapped[str] = mapped_column(String(160))
    interval_minutes: Mapped[int] = mapped_column(Integer)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    next_run_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    last_run_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    last_status: Mapped[str] = mapped_column(String(16), default="")
    last_message: Mapped[str] = mapped_column(Text, default="")


class ResearchLog(Base):
    """Every call to a source or AI provider: status, items and quota units used."""
    __tablename__ = "research_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String(24), index=True)
    action: Mapped[str] = mapped_column(String(60), default="")
    status: Mapped[str] = mapped_column(String(16))  # ok|error|skipped
    units: Mapped[int] = mapped_column(Integer, default=0)
    items: Mapped[int] = mapped_column(Integer, default=0)
    message: Mapped[str] = mapped_column(Text, default="")
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    at: Mapped[datetime] = mapped_column(TS, default=utcnow, index=True)


class TrendReport(Base):
    __tablename__ = "trend_reports"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), index=True)  # daily|weekly
    body: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow)


class TrendSettings(Base):
    __tablename__ = "trend_settings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    automation: Mapped[str] = mapped_column(String(16), default="approval")  # approval | automatic
    automation_confirmed_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    auto_reels_per_day: Mapped[int] = mapped_column(Integer, default=1)
    min_score: Mapped[int] = mapped_column(Integer, default=60)
    language: Mapped[str] = mapped_column(String(8), default="en")
    seeded: Mapped[bool] = mapped_column(Boolean, default=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor: Mapped[str] = mapped_column(String(120))
    action: Mapped[str] = mapped_column(String(60), index=True)
    target: Mapped[str] = mapped_column(String(160), default="")
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    at: Mapped[datetime] = mapped_column(TS, default=utcnow, index=True)
