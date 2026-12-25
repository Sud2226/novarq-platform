"""Studio tables. Publishing reuses the existing reels, approvals and publish_jobs tables."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base
from ..models import utcnow

TS = DateTime(timezone=True)


class StudioProject(Base):
    """A project with its brief, research, story concept and sound settings."""
    __tablename__ = "studio_projects"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    topic: Mapped[str] = mapped_column(String(120), default="", index=True)
    format: Mapped[str] = mapped_column(String(16), index=True)  # reel|image|carousel|story|package
    idea: Mapped[str] = mapped_column(Text, default="")
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    brief: Mapped[dict] = mapped_column(JSON, default=dict)
    brief_status: Mapped[str] = mapped_column(String(12), default="none")  # none|draft|approved
    research: Mapped[dict] = mapped_column(JSON, default=dict)
    research_status: Mapped[str] = mapped_column(String(12), default="none")  # none|draft|approved|skipped
    story: Mapped[dict] = mapped_column(JSON, default=dict)
    audio: Mapped[dict] = mapped_column(JSON, default=dict)
    brand_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    parent_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)  # the package it belongs to
    reel_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # set when sent for approval and publishing
    render_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # latest finished video
    job_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sample: Mapped[str] = mapped_column(String(60), default="")
    created_by: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(TS, default=utcnow, onupdate=utcnow, index=True)


class StudioScene(Base):
    """A storyboard scene, or a slide in a carousel or story."""
    __tablename__ = "studio_scenes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("studio_projects.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(160), default="")
    chapter: Mapped[str] = mapped_column(String(160), default="")  # long videos (migration 5)
    duration: Mapped[float] = mapped_column(Float, default=5.0)
    narration: Mapped[str] = mapped_column(Text, default="")
    visual: Mapped[str] = mapped_column(Text, default="")
    image_prompt: Mapped[str] = mapped_column(Text, default="")
    video_prompt: Mapped[str] = mapped_column(Text, default="")
    camera: Mapped[str] = mapped_column(String(20), default="push_in")
    lighting: Mapped[str] = mapped_column(Text, default="")
    environment: Mapped[str] = mapped_column(Text, default="")
    characters: Mapped[str] = mapped_column(Text, default="")
    on_screen_text: Mapped[str] = mapped_column(Text, default="")
    text_position: Mapped[str] = mapped_column(String(10), default="top")  # top|middle|bottom
    transition: Mapped[str] = mapped_column(String(16), default="crossfade")
    audio_direction: Mapped[str] = mapped_column(Text, default="")
    archive_query: Mapped[str] = mapped_column(String(200), default="")
    image_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    clip_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    voice_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    warnings: Mapped[list] = mapped_column(JSON, default=list)
    error: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(TS, default=utcnow, onupdate=utcnow)


class StudioMedia(Base):
    """Every picture, clip, voice, upload and finished file. Old generations stay, so any of them can be used again."""
    __tablename__ = "studio_media"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int | None] = mapped_column(ForeignKey("studio_projects.id", ondelete="SET NULL"), nullable=True, index=True)
    scene_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(12), index=True)  # image|video|audio|document|render|export
    origin: Mapped[str] = mapped_column(String(12))  # generated|uploaded|archive|composed|render
    key: Mapped[str] = mapped_column(String(300))
    name: Mapped[str] = mapped_column(String(200), default="")
    mime: Mapped[str] = mapped_column(String(80), default="")
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration: Mapped[float | None] = mapped_column(Float, nullable=True)
    size: Mapped[int] = mapped_column(Integer, default=0)
    provider: Mapped[str] = mapped_column(String(80), default="")
    prompt: Mapped[str] = mapped_column(Text, default="")
    parent_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    meta: Mapped[dict] = mapped_column(JSON, default=dict)  # licence, author, role, checks, text of documents
    created_by: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow)


class StudioVersion(Base):
    __tablename__ = "studio_versions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("studio_projects.id", ondelete="CASCADE"), index=True)
    label: Mapped[str] = mapped_column(String(160))
    snapshot: Mapped[dict] = mapped_column(JSON)
    created_by: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow)


class BrandProfile(Base):
    __tablename__ = "brand_profiles"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    tagline: Mapped[str] = mapped_column(String(200), default="")
    tone: Mapped[str] = mapped_column(Text, default="")
    colors: Mapped[list] = mapped_column(JSON, default=list)  # [text, accent]
    logo_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    logo_position: Mapped[str] = mapped_column(String(16), default="top_right")
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(TS, default=utcnow)


class CreativePreference(Base):
    __tablename__ = "studio_preferences"
    username: Mapped[str] = mapped_column(String(120), primary_key=True)
    data: Mapped[dict] = mapped_column(JSON, default=dict)


class AIUsage(Base):
    """One row per paid call. Failed calls are kept with no cost, so bills can be compared with the provider's."""
    __tablename__ = "ai_usage"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(12), index=True)  # text|image|video|voice
    area: Mapped[str] = mapped_column(String(12), default="studio", index=True)  # studio|series|trends|social (migration 6)
    provider: Mapped[str] = mapped_column(String(80))
    units: Mapped[float] = mapped_column(Float, default=1)
    unit: Mapped[str] = mapped_column(String(16), default="call")
    estimated_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    actual_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(8), default="ok")  # ok|failed
    message: Mapped[str] = mapped_column(Text, default="")
    username: Mapped[str] = mapped_column(String(120), default="")
    at: Mapped[datetime] = mapped_column(TS, default=utcnow, index=True)
