"""Database schema. Works on PostgreSQL (production) and SQLite (local dev / tests)."""
from __future__ import annotations

import enum
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class FactStatus(str, enum.Enum):
    candidate = "candidate"        # proposed (by AI or editor), not usable in scripts
    source_checked = "source_checked"  # sources reachable + key terms found; still needs a human
    verified = "verified"          # editor-verified; usable in scripts
    rejected = "rejected"


class Scope(str, enum.Enum):
    national = "national"
    mumbai = "mumbai"
    regional = "regional"
    international_in_india = "international_in_india"  # international trend that became popular in India
    global_ = "global"  # worldwide fact with no India-specific evidence yet


class ReelStatus(str, enum.Enum):
    draft = "draft"
    generating = "generating"
    failed = "failed"
    pending_approval = "pending_approval"
    approved = "approved"
    rejected = "rejected"
    scheduled = "scheduled"
    published = "published"


class PublishStatus(str, enum.Enum):
    scheduled = "scheduled"
    publishing = "publishing"
    retry_wait = "retry_wait"
    published = "published"
    failed = "failed"
    cancelled = "cancelled"


class Fact(Base):
    __tablename__ = "facts"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    year: Mapped[int] = mapped_column(Integer, index=True)
    year_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    category: Mapped[str] = mapped_column(String(40), index=True)
    scope: Mapped[str] = mapped_column(String(32), default=Scope.national.value)
    title: Mapped[str] = mapped_column(String(200))
    headline: Mapped[str] = mapped_column(String(60), default="")
    claim: Mapped[str] = mapped_column(Text)  # the sourced, checkable statement
    narration: Mapped[str] = mapped_column(Text, default="")  # short script-ready version of the claim
    memory_line: Mapped[str] = mapped_column(Text, default="")  # editorial, non-factual nostalgic line
    motif: Mapped[str] = mapped_column(String(40), default="memory_card")
    motif_params: Mapped[dict] = mapped_column(JSON, default=dict)
    tags: Mapped[list] = mapped_column(JSON, default=list)
    sources: Mapped[list] = mapped_column(JSON, default=list)  # [{url,title,publisher,accessed}]
    status: Mapped[str] = mapped_column(String(20), default=FactStatus.candidate.value, index=True)
    verification_note: Mapped[str] = mapped_column(Text, default="")
    source_check: Mapped[dict] = mapped_column(JSON, default=dict)
    verified_by: Mapped[str] = mapped_column(String(120), default="")
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Series(Base):
    __tablename__ = "series"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)  # e.g. S02
    title: Mapped[str] = mapped_column(String(160))
    theme: Mapped[str] = mapped_column(Text, default="")
    categories: Mapped[list] = mapped_column(JSON, default=list)
    color: Mapped[str] = mapped_column(String(16), default="#f5b041")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    episodes: Mapped[list[Episode]] = relationship(back_populates="series", order_by="Episode.number")


class Episode(Base):
    __tablename__ = "episodes"
    __table_args__ = (UniqueConstraint("series_id", "number"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    series_id: Mapped[int] = mapped_column(ForeignKey("series.id", ondelete="CASCADE"))
    number: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(200))
    brief: Mapped[str] = mapped_column(Text, default="")
    focus_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    year_from: Mapped[int | None] = mapped_column(Integer, nullable=True)
    year_to: Mapped[int | None] = mapped_column(Integer, nullable=True)
    categories: Mapped[list] = mapped_column(JSON, default=list)
    fact_ids: Mapped[list] = mapped_column(JSON, default=list)  # optional pinned facts
    language: Mapped[str] = mapped_column(String(8), default="en")  # en | hi | mr (migration 4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    series: Mapped[Series] = relationship(back_populates="episodes")
    reels: Mapped[list[Reel]] = relationship(back_populates="episode", order_by="Reel.id")


class Reel(Base):
    __tablename__ = "reels"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    episode_id: Mapped[int] = mapped_column(ForeignKey("episodes.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(24), default=ReelStatus.draft.value, index=True)
    title: Mapped[str] = mapped_column(String(200), default="")
    script: Mapped[dict] = mapped_column(JSON, default=dict)
    storyboard: Mapped[dict] = mapped_column(JSON, default=dict)
    stages: Mapped[dict] = mapped_column(JSON, default=dict)  # stage -> {status, provider, started, finished, error}
    caption: Mapped[str] = mapped_column(Text, default="")
    hashtags: Mapped[list] = mapped_column(JSON, default=list)
    fact_ids: Mapped[list] = mapped_column(JSON, default=list)
    video_key: Mapped[str] = mapped_column(String(300), default="")
    cover_key: Mapped[str] = mapped_column(String(300), default="")
    duration_s: Mapped[float] = mapped_column(Float, default=0.0)
    render_meta: Mapped[dict] = mapped_column(JSON, default=dict)
    music_asset_id: Mapped[int | None] = mapped_column(ForeignKey("assets.id", ondelete="SET NULL"), nullable=True)
    error: Mapped[str] = mapped_column(Text, default="")
    trend_topic_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # set when a trend started this reel (migration 4)
    predicted_score: Mapped[float | None] = mapped_column(Float, nullable=True)  # the trend score at that moment
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    episode: Mapped[Episode] = relationship(back_populates="reels")
    approvals: Mapped[list[Approval]] = relationship(back_populates="reel", order_by="Approval.id")


class Approval(Base):
    __tablename__ = "approvals"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reel_id: Mapped[int] = mapped_column(ForeignKey("reels.id", ondelete="CASCADE"), index=True)
    decision: Mapped[str] = mapped_column(String(16))  # approved | rejected | revoked
    note: Mapped[str] = mapped_column(Text, default="")
    decided_by: Mapped[str] = mapped_column(String(80), default="editor")
    video_key: Mapped[str] = mapped_column(String(300), default="")  # exact render that was approved
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    reel: Mapped[Reel] = relationship(back_populates="approvals")


class Asset(Base):
    __tablename__ = "assets"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))  # image | audio | music | video | cover
    key: Mapped[str] = mapped_column(String(300))
    reel_id: Mapped[int | None] = mapped_column(ForeignKey("reels.id", ondelete="SET NULL"), nullable=True)
    label: Mapped[str] = mapped_column(String(200), default="")
    license: Mapped[str] = mapped_column(Text, default="")  # required for uploaded music
    meta: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(40))  # generate_reel | publish | refresh_insights ...
    reel_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(16), default="queued")  # queued|running|done|failed
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    log: Mapped[list] = mapped_column(JSON, default=list)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class InstagramAccount(Base):
    __tablename__ = "instagram_accounts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ig_user_id: Mapped[str] = mapped_column(String(64), unique=True)
    username: Mapped[str] = mapped_column(String(120), default="")
    account_type: Mapped[str] = mapped_column(String(40), default="")
    access_token_enc: Mapped[str] = mapped_column(Text)  # Fernet-encrypted long-lived token. Never a password.
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    token_refreshed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    scopes: Mapped[list] = mapped_column(JSON, default=list)
    followers_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    connected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # --- added in migration 2 (multi-account integration) ---
    name: Mapped[str] = mapped_column(String(200), default="")
    profile_picture_url: Mapped[str] = mapped_column(Text, default="")  # Meta CDN URL; expires, refreshed on sync
    media_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    app_id: Mapped[str] = mapped_column(String(40), default="")  # Meta app the token was issued to
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="")
    reauth_required: Mapped[bool] = mapped_column(Boolean, default=False)  # set only when Meta rejects the token/permission
    permission_checks: Mapped[dict] = mapped_column(JSON, default=dict)  # scope -> {status, detail, checked_at}


class IntegrationSetting(Base):
    """Admin-editable integration config. One row per provider ('instagram').

    Credentials here override INSTAGRAM_APP_ID / INSTAGRAM_APP_SECRET only when BOTH are saved.
    The app secret is Fernet-encrypted with APP_SECRET_KEY and never returned by the API.
    """
    __tablename__ = "integration_settings"
    provider: Mapped[str] = mapped_column(String(40), primary_key=True)
    app_id: Mapped[str] = mapped_column(String(40), default="")
    app_secret_enc: Mapped[str] = mapped_column(Text, default="")
    config_id: Mapped[str] = mapped_column(String(40), default="")  # Unified Login configuration (added in migration 3)
    api_version: Mapped[str] = mapped_column(String(16), default="")  # empty = use INSTAGRAM_API_VERSION
    public_base_url: Mapped[str] = mapped_column(String(300), default="")  # empty = use API_PUBLIC_URL
    validation_status: Mapped[str] = mapped_column(String(24), default="never")  # never|rejected|error|verified (app_recognised: old rows)
    validation_message: Mapped[str] = mapped_column(Text, default="")
    validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    validated_app_id: Mapped[str] = mapped_column(String(40), default="")
    secret_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_test: Mapped[dict] = mapped_column(JSON, default=dict)
    last_test_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class OAuthState(Base):
    __tablename__ = "oauth_states"
    state: Mapped[str] = mapped_column(String(80), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    used: Mapped[bool] = mapped_column(Boolean, default=False)
    # --- added in migration 2: the exact values used to start this login, replayed at token exchange ---
    redirect_uri: Mapped[str] = mapped_column(String(400), default="")
    app_id: Mapped[str] = mapped_column(String(40), default="")
    expected_account_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # set by "Reauthorize"
    # --- added in migration 5: who started it, for which platform, and where to go back to ---
    platform: Mapped[str] = mapped_column(String(20), default="instagram")
    owner: Mapped[str] = mapped_column(String(80), default="")
    owner_name: Mapped[str] = mapped_column(String(120), default="")
    return_to: Mapped[str] = mapped_column(String(200), default="")
    verifier: Mapped[str] = mapped_column(String(128), default="")


class PublishJob(Base):
    __tablename__ = "publish_jobs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reel_id: Mapped[int] = mapped_column(ForeignKey("reels.id", ondelete="CASCADE"), index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("instagram_accounts.id", ondelete="CASCADE"))
    approval_id: Mapped[int] = mapped_column(ForeignKey("approvals.id"))
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)  # UTC
    timezone: Mapped[str] = mapped_column(String(40), default="Asia/Kolkata")
    status: Mapped[str] = mapped_column(String(16), default=PublishStatus.scheduled.value, index=True)
    container_id: Mapped[str] = mapped_column(String(64), default="")
    container_created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    media_id: Mapped[str] = mapped_column(String(64), default="")
    permalink: Mapped[str] = mapped_column(String(300), default="")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="")
    history: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ScheduleSlot(Base):
    """Weekly publishing rule, e.g. Monday 19:30 IST -> Mumbai Nostalgia."""
    __tablename__ = "schedule_slots"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    weekday: Mapped[int] = mapped_column(Integer)  # 0=Monday
    time_local: Mapped[str] = mapped_column(String(5))  # HH:MM in policy timezone
    series_id: Mapped[int | None] = mapped_column(ForeignKey("series.id", ondelete="SET NULL"), nullable=True)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("instagram_accounts.id", ondelete="SET NULL"), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class PublishingPolicy(Base):
    """Single-row settings. Defaults are the safe ones: approve every post, no auto-filling."""
    __tablename__ = "publishing_policy"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    mode: Mapped[str] = mapped_column(String(32), default="approve_each")  # approve_each | auto_approve
    auto_fill_slots: Mapped[bool] = mapped_column(Boolean, default=False)
    policy_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    policy_confirmed_text: Mapped[str] = mapped_column(Text, default="")
    max_posts_per_day: Mapped[int] = mapped_column(Integer, default=2)
    timezone: Mapped[str] = mapped_column(String(40), default="Asia/Kolkata")
    mark_ai_generated: Mapped[bool] = mapped_column(Boolean, default=True)
    share_to_feed: Mapped[bool] = mapped_column(Boolean, default=True)


class MediaInsight(Base):
    __tablename__ = "media_insights"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    publish_job_id: Mapped[int] = mapped_column(ForeignKey("publish_jobs.id", ondelete="CASCADE"), index=True)
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AccountSnapshot(Base):
    __tablename__ = "account_snapshots"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("instagram_accounts.id", ondelete="CASCADE"), index=True)
    followers_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    media_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
