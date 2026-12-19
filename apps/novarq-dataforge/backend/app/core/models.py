"""Relational metadata store (PostgreSQL in production, SQLite for local/dev).

Bulk data never lives in these tables: every dataset/sheet is materialised as Parquet in object
storage and referenced by path. These tables hold metadata, configuration, job state and audit.
Tables for later phases (columns, validation, reconciliation, exceptions, connections, schedules,
snapshots) are declared now so the schema is complete from day one.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def _id() -> str:
    return uuid.uuid4().hex


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


# ---------------------------------------------------------------- tenancy & identity (Phase 7)
class Tenant(Base, TimestampMixin):
    __tablename__ = "tenants"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    retention_days: Mapped[int] = mapped_column(Integer, default=365)


class User(Base, TimestampMixin):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    email: Mapped[str] = mapped_column(String(320))
    full_name: Mapped[str] = mapped_column(String(200), default="")
    role: Mapped[str] = mapped_column(String(32), default="analyst")  # admin | designer | analyst | approver | viewer
    password_hash: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    __table_args__ = (UniqueConstraint("tenant_id", "email"),)


# ---------------------------------------------------------------- ingestion
class Dataset(Base, TimestampMixin):
    """One uploaded (or connector-fetched) file. ZIP members become child datasets."""

    __tablename__ = "datasets"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(500))
    logical_name: Mapped[str] = mapped_column(String(500), index=True)  # e.g. "Loan_Details" across versions
    version: Mapped[int] = mapped_column(Integer, default=1)
    file_type: Mapped[str] = mapped_column(String(16))
    size_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    storage_path: Mapped[str] = mapped_column(String(1000))
    source_kind: Mapped[str] = mapped_column(String(32), default="upload")  # upload | zip_member | connector
    parent_id: Mapped[str | None] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"))
    connection_id: Mapped[str | None] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending | processing | ready | failed
    error: Mapped[str | None] = mapped_column(Text)
    uploaded_by: Mapped[str | None] = mapped_column(String(32))
    sheets: Mapped[list[Sheet]] = relationship(back_populates="dataset", cascade="all, delete-orphan", order_by="Sheet.position")


class Sheet(Base, TimestampMixin):
    """A worksheet (or the single table of a CSV/JSON) materialised as Parquet."""

    __tablename__ = "sheets"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(255))
    position: Mapped[int] = mapped_column(Integer, default=0)
    header_row: Mapped[int] = mapped_column(Integer, default=0)
    row_count: Mapped[int] = mapped_column(BigInteger, default=0)
    column_count: Mapped[int] = mapped_column(Integer, default=0)
    parquet_path: Mapped[str | None] = mapped_column(String(1000))
    columns: Mapped[list] = mapped_column(JSON, default=list)  # [{name, original_name, dtype, inferred_type, null_count, distinct_estimate, sample}]
    status: Mapped[str] = mapped_column(String(16), default="ready")
    error: Mapped[str | None] = mapped_column(Text)
    dataset: Mapped[Dataset] = relationship(back_populates="sheets")


# ---------------------------------------------------------------- templates & configuration
class Template(Base, TimestampMixin):
    """Reusable master template: sources, relationships, target structure, rules, naming, output."""

    __tablename__ = "templates"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    version: Mapped[int] = mapped_column(Integer, default=1)
    config: Mapped[dict] = mapped_column(JSON, default=dict)  # see engine/consolidate.py ConsolidationSpec
    file_name_pattern: Mapped[str] = mapped_column(String(300), default="NOVARQ_Master_{YYYYMMDD}_{HHMM}")
    output_format: Mapped[str] = mapped_column(String(16), default="xlsx")
    status: Mapped[str] = mapped_column(String(16), default="draft")  # draft | pending_approval | approved
    approved_by: Mapped[str | None] = mapped_column(String(32))
    created_by: Mapped[str | None] = mapped_column(String(32))


class TemplateVersion(Base, TimestampMixin):
    __tablename__ = "template_versions"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    template_id: Mapped[str] = mapped_column(ForeignKey("templates.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    config: Mapped[dict] = mapped_column(JSON)
    change_note: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[str | None] = mapped_column(String(32))


class ColumnDefinition(Base, TimestampMixin):
    """Target column of a master template (Phase 2): the 19 configurable parameters live here."""

    __tablename__ = "column_definitions"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    template_id: Mapped[str] = mapped_column(ForeignKey("templates.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(255))
    source_expr: Mapped[str | None] = mapped_column(Text)  # source column reference or formula
    data_type: Mapped[str] = mapped_column(String(32), default="string")
    spec: Mapped[dict] = mapped_column(JSON, default=dict)  # format, mandatory, min/max len/value, default, null/dup handling, formatting, conditional rules


class ValidationRule(Base, TimestampMixin):
    __tablename__ = "validation_rules"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    template_id: Mapped[str] = mapped_column(ForeignKey("templates.id", ondelete="CASCADE"), index=True)
    category: Mapped[str] = mapped_column(String(32))  # structural | data | business | cross_file
    name: Mapped[str] = mapped_column(String(200))
    severity: Mapped[str] = mapped_column(String(16), default="error")
    definition: Mapped[dict] = mapped_column(JSON, default=dict)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class ReconciliationRule(Base, TimestampMixin):
    __tablename__ = "reconciliation_rules"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    template_id: Mapped[str] = mapped_column(ForeignKey("templates.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    definition: Mapped[dict] = mapped_column(JSON, default=dict)  # left/right source, keys, match mode, compare columns, tolerance


# ---------------------------------------------------------------- execution
class Job(Base, TimestampMixin):
    """Background job. Durable: survives restarts; 'running' jobs are re-queued on boot."""

    __tablename__ = "jobs"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    kind: Mapped[str] = mapped_column(String(32))  # ingest | consolidate | export | validate | reconcile
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True)  # queued | running | succeeded | failed | cancelled
    progress: Mapped[float] = mapped_column(default=0.0)
    message: Mapped[str] = mapped_column(Text, default="")
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    checkpoint: Mapped[dict] = mapped_column(JSON, default=dict)  # committed stages, used for idempotent recovery
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)
    logs: Mapped[list] = mapped_column(JSON, default=list)
    template_id: Mapped[str | None] = mapped_column(String(32))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[str | None] = mapped_column(String(32))


class Output(Base, TimestampMixin):
    __tablename__ = "outputs"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    job_id: Mapped[str | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"), index=True)
    kind: Mapped[str] = mapped_column(String(32), default="master")  # master | exception_report | change_report
    file_name: Mapped[str] = mapped_column(String(500))
    format: Mapped[str] = mapped_column(String(16))
    storage_path: Mapped[str] = mapped_column(String(1000))
    size_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    row_count: Mapped[int] = mapped_column(BigInteger, default=0)
    meta: Mapped[dict] = mapped_column(JSON, default=dict)


class ExceptionRecord(Base, TimestampMixin):
    """Row-level exception (Phase 4/5). Bulk exceptions are also kept in Parquet next to the job."""

    __tablename__ = "exceptions"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    category: Mapped[str] = mapped_column(String(48), index=True)
    source_file: Mapped[str] = mapped_column(String(500), default="")
    source_sheet: Mapped[str] = mapped_column(String(255), default="")
    source_row: Mapped[int | None] = mapped_column(BigInteger)
    record_key: Mapped[str] = mapped_column(String(255), default="")
    column_name: Mapped[str] = mapped_column(String(255), default="")
    expected_value: Mapped[str] = mapped_column(Text, default="")
    actual_value: Mapped[str] = mapped_column(Text, default="")
    error_type: Mapped[str] = mapped_column(String(64), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    severity: Mapped[str] = mapped_column(String(16), default="error")
    rule_name: Mapped[str] = mapped_column(String(200), default="")
    suggested_correction: Mapped[str] = mapped_column(Text, default="")
    resolution_status: Mapped[str] = mapped_column(String(16), default="open")
    assigned_to: Mapped[str | None] = mapped_column(String(32))


class Connection(Base, TimestampMixin):
    """External source (DB, SFTP, Gmail, Outlook, REST, SAP...). Secrets are stored encrypted."""

    __tablename__ = "connections"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(32))
    config: Mapped[dict] = mapped_column(JSON, default=dict)  # non-secret settings
    secret_ciphertext: Mapped[str | None] = mapped_column(Text)
    last_test_status: Mapped[str | None] = mapped_column(String(16))
    last_tested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Schedule(Base, TimestampMixin):
    __tablename__ = "schedules"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    template_id: Mapped[str] = mapped_column(ForeignKey("templates.id", ondelete="CASCADE"))
    connection_id: Mapped[str | None] = mapped_column(ForeignKey("connections.id", ondelete="SET NULL"))
    cron: Mapped[str] = mapped_column(String(64))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MasterSnapshot(Base, TimestampMixin):
    """Versioned master output used for incremental processing (new / modified / deleted detection)."""

    __tablename__ = "master_snapshots"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    template_id: Mapped[str] = mapped_column(ForeignKey("templates.id", ondelete="CASCADE"), index=True)
    job_id: Mapped[str | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))
    version: Mapped[int] = mapped_column(Integer)
    parquet_path: Mapped[str] = mapped_column(String(1000))
    row_count: Mapped[int] = mapped_column(BigInteger, default=0)
    key_columns: Mapped[list] = mapped_column(JSON, default=list)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    user_id: Mapped[str | None] = mapped_column(String(32))
    action: Mapped[str] = mapped_column(String(64))
    entity_type: Mapped[str] = mapped_column(String(32))
    entity_id: Mapped[str | None] = mapped_column(String(64))
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
