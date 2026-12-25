"""Social accounts, publications and results. The older reel publishing tables stay in use for the nostalgia series."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db import Base
from ..models import utcnow

TS = DateTime(timezone=True)


class SocialApp(Base):
    """The developer app used to connect a platform. Secrets are encrypted and never returned."""
    __tablename__ = "social_apps"
    platform: Mapped[str] = mapped_column(String(20), primary_key=True)  # youtube|facebook
    client_id: Mapped[str] = mapped_column(String(200), default="")
    secret_enc: Mapped[str] = mapped_column(Text, default="")
    config_id: Mapped[str] = mapped_column(String(40), default="")  # Facebook Login for Business configuration
    updated_by: Mapped[str] = mapped_column(String(120), default="")
    updated_at: Mapped[datetime] = mapped_column(TS, default=utcnow, onupdate=utcnow)


class SocialAccount(Base):
    """One Instagram account, YouTube channel or Facebook Page. Instagram tokens stay in instagram_accounts (ig_id)."""
    __tablename__ = "social_accounts"
    __table_args__ = (UniqueConstraint("platform", "external_id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    platform: Mapped[str] = mapped_column(String(20), index=True)
    external_id: Mapped[str] = mapped_column(String(80))
    ig_id: Mapped[int | None] = mapped_column(ForeignKey("instagram_accounts.id", ondelete="CASCADE"), nullable=True, unique=True)
    owner: Mapped[str] = mapped_column(String(80), default="", index=True)  # platform user id; empty = connected before owners existed
    owner_name: Mapped[str] = mapped_column(String(120), default="")
    shared: Mapped[bool] = mapped_column(Boolean, default=False)  # everyone who can use the studio may publish to it
    name: Mapped[str] = mapped_column(String(200), default="")
    handle: Mapped[str] = mapped_column(String(200), default="")
    label: Mapped[str] = mapped_column(String(120), default="")  # the person's own name for it
    account_type: Mapped[str] = mapped_column(String(60), default="")
    avatar_url: Mapped[str] = mapped_column(Text, default="")
    url: Mapped[str] = mapped_column(String(300), default="")
    token_enc: Mapped[str] = mapped_column(Text, default="")
    refresh_enc: Mapped[str] = mapped_column(Text, default="")
    expires_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)  # of the short token when there is a refresh token
    scopes: Mapped[list] = mapped_column(JSON, default=list)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    can_publish: Mapped[bool] = mapped_column(Boolean, default=True)
    problem: Mapped[str] = mapped_column(Text, default="")  # why it can't publish
    reauth_required: Mapped[bool] = mapped_column(Boolean, default=False)
    last_error: Mapped[str] = mapped_column(Text, default="")
    daily_limit: Mapped[int] = mapped_column(Integer, default=10)
    defaults: Mapped[dict] = mapped_column(JSON, default=dict)  # platform fields filled in for new posts
    stats: Mapped[dict] = mapped_column(JSON, default=dict)  # latest account numbers; null = the platform doesn't provide it
    connected_at: Mapped[datetime] = mapped_column(TS, default=utcnow)
    last_sync_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)


class Publication(Base):
    """One piece of content and its shared text. Each destination is a PublicationTarget."""
    __tablename__ = "publications"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner: Mapped[str] = mapped_column(String(80), default="", index=True)
    owner_name: Mapped[str] = mapped_column(String(120), default="")
    title: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(12))  # video|image|carousel
    source: Mapped[dict] = mapped_column(JSON, default=dict)  # {type: project|reel|media, id}
    media: Mapped[list] = mapped_column(JSON, default=list)  # studio_media ids, in order
    cover_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    text: Mapped[str] = mapped_column(Text, default="")  # what it is about, the base for each platform's text
    fingerprint: Mapped[str] = mapped_column(String(64), default="", index=True)  # of the files, for duplicate checks
    ai_generated: Mapped[bool] = mapped_column(Boolean, default=True)
    confirmed_by: Mapped[str] = mapped_column(String(120), default="")
    confirmed_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    job_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(TS, default=utcnow, onupdate=utcnow)
    targets: Mapped[list[PublicationTarget]] = relationship(back_populates="publication", order_by="PublicationTarget.id", cascade="all, delete-orphan")


class PublicationTarget(Base):
    """One destination account: its own text, time, status, retries and result."""
    __tablename__ = "publication_targets"
    __table_args__ = (UniqueConstraint("publication_id", "account_id"), Index("ix_targets_due", "status", "next_attempt_at"))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    publication_id: Mapped[int] = mapped_column(ForeignKey("publications.id", ondelete="CASCADE"), index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("social_accounts.id", ondelete="CASCADE"), index=True)
    format: Mapped[str] = mapped_column(String(12))  # reel|video|image|carousel|story
    fields: Mapped[dict] = mapped_column(JSON, default=dict)
    media_override: Mapped[list | None] = mapped_column(JSON, nullable=True)  # a version made for this platform's shape
    status: Mapped[str] = mapped_column(String(16), default="draft", index=True)
    scheduled_at: Mapped[datetime | None] = mapped_column(TS, nullable=True, index=True)
    timezone: Mapped[str] = mapped_column(String(40), default="Asia/Kolkata")
    next_attempt_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    claimed_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)  # failures, not status checks
    state: Mapped[dict] = mapped_column(JSON, default=dict)  # where the upload got to, so a restart never posts twice
    progress: Mapped[int] = mapped_column(Integer, default=0)
    external_id: Mapped[str] = mapped_column(String(120), default="")
    permalink: Mapped[str] = mapped_column(String(400), default="")
    last_error: Mapped[str] = mapped_column(Text, default="")
    note: Mapped[str] = mapped_column(Text, default="")  # published, but something small didn't work
    stats: Mapped[dict] = mapped_column(JSON, default=dict)
    stats_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(TS, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow)
    publication: Mapped[Publication] = relationship(back_populates="targets")
    account: Mapped[SocialAccount] = relationship()


class PublicationLog(Base):
    __tablename__ = "publication_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    target_id: Mapped[int] = mapped_column(ForeignKey("publication_targets.id", ondelete="CASCADE"), index=True)
    event: Mapped[str] = mapped_column(String(40))
    detail: Mapped[str] = mapped_column(Text, default="")
    at: Mapped[datetime] = mapped_column(TS, default=utcnow)


class SocialAccountStat(Base):
    """One row per account per day."""
    __tablename__ = "social_account_stats"
    __table_args__ = (UniqueConstraint("account_id", "day"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("social_accounts.id", ondelete="CASCADE"), index=True)
    day: Mapped[str] = mapped_column(String(10))
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)


class PublicationStat(Base):
    """Numbers of one published post, one row per day."""
    __tablename__ = "publication_stats"
    __table_args__ = (UniqueConstraint("target_id", "day"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    target_id: Mapped[int] = mapped_column(ForeignKey("publication_targets.id", ondelete="CASCADE"), index=True)
    day: Mapped[str] = mapped_column(String(10))
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)


class SocialNotice(Base):
    """Things a person has to know: a failed post, an account that needs signing in again, a weekly report."""
    __tablename__ = "social_notices"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner: Mapped[str] = mapped_column(String(80), default="", index=True)
    tone: Mapped[str] = mapped_column(String(8), default="info")
    text: Mapped[str] = mapped_column(Text)
    link: Mapped[str] = mapped_column(String(200), default="")
    key: Mapped[str] = mapped_column(String(80), default="", index=True)
    read: Mapped[bool] = mapped_column(Boolean, default=False)
    at: Mapped[datetime] = mapped_column(TS, default=utcnow, index=True)


class SocialReport(Base):
    __tablename__ = "social_reports"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner: Mapped[str] = mapped_column(String(80), default="", index=True)
    week: Mapped[str] = mapped_column(String(10))  # the Monday it covers from
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    at: Mapped[datetime] = mapped_column(TS, default=utcnow)
