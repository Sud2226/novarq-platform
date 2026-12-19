"""Relational data model. Every tenant-owned table carries org_id (indexed) for isolation."""
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import (JSON, Boolean, Column, DateTime, Float, ForeignKey, Integer, Numeric, String, Table, Text,
                        UniqueConstraint, Index, func)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


def uid() -> str:
    return str(uuid.uuid4())


def now() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now,
                                                 server_default=func.now())


class TenantMixin(TimestampMixin):
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)

    @classmethod
    def _org_fk(cls):
        return mapped_column(String(36), ForeignKey("organisations.id", ondelete="CASCADE"), index=True)


# ---------------------------------------------------------------- organisation / identity
class SubscriptionPlan(TimestampMixin, Base):
    __tablename__ = "subscription_plans"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    key: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    price_monthly_inr: Mapped[int] = mapped_column(Integer, default=0)
    max_users: Mapped[int] = mapped_column(Integer, default=3)
    max_digital_employees: Mapped[int] = mapped_column(Integer, default=2)
    max_executions_month: Mapped[int] = mapped_column(Integer, default=200)
    max_documents_month: Mapped[int] = mapped_column(Integer, default=100)
    features: Mapped[list] = mapped_column(JSON, default=list)


class Organisation(TimestampMixin, Base):
    __tablename__ = "organisations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    name: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    org_type: Mapped[str] = mapped_column(String(20), default="micro")  # micro|small|medium|enterprise
    industry: Mapped[str] = mapped_column(String(80), default="other")
    gstin: Mapped[Optional[str]] = mapped_column(String(15))
    address: Mapped[Optional[str]] = mapped_column(Text)
    country: Mapped[str] = mapped_column(String(60), default="India")
    timezone: Mapped[str] = mapped_column(String(60), default="Asia/Kolkata")
    settings: Mapped[dict] = mapped_column(JSON, default=dict)
    onboarded: Mapped[bool] = mapped_column(Boolean, default=False)
    plan_id: Mapped[Optional[str]] = mapped_column(ForeignKey("subscription_plans.id"))
    subscription_status: Mapped[str] = mapped_column(String(20), default="active")
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    plan = relationship("SubscriptionPlan")


role_permissions = Table(
    "role_permissions", Base.metadata,
    Column("role_id", String(36), ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
    Column("permission_id", String(36), ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True),
)


class Permission(Base):
    __tablename__ = "permissions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    key: Mapped[str] = mapped_column(String(60), unique=True)
    description: Mapped[str] = mapped_column(String(200), default="")


class Role(TimestampMixin, Base):
    __tablename__ = "roles"
    __table_args__ = (UniqueConstraint("org_id", "key"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    org_id: Mapped[Optional[str]] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    key: Mapped[str] = mapped_column(String(60))
    name: Mapped[str] = mapped_column(String(80))
    is_system: Mapped[bool] = mapped_column(Boolean, default=True)
    permissions = relationship("Permission", secondary=role_permissions, lazy="selectin")


class Department(TenantMixin, Base):
    __tablename__ = "departments"
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[Optional[str]] = mapped_column(Text)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class User(TenantMixin, Base):
    __tablename__ = "users"
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(160))
    password_hash: Mapped[str] = mapped_column(String(200))
    role_id: Mapped[str] = mapped_column(ForeignKey("roles.id"))
    department_id: Mapped[Optional[str]] = mapped_column(ForeignKey("departments.id", ondelete="SET NULL"))
    job_title: Mapped[Optional[str]] = mapped_column(String(120))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    token_version: Mapped[int] = mapped_column(Integer, default=0)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    role = relationship("Role", lazy="joined")
    department = relationship("Department")


# ---------------------------------------------------------------- digital workforce
class DigitalEmployee(TenantMixin, Base):
    __tablename__ = "digital_employees"
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    role_title: Mapped[str] = mapped_column(String(120), default="")
    avatar: Mapped[str] = mapped_column(String(40), default="bot-blue")
    department_id: Mapped[Optional[str]] = mapped_column(ForeignKey("departments.id", ondelete="SET NULL"))
    responsibilities: Mapped[list] = mapped_column(JSON, default=list)
    skills: Mapped[list] = mapped_column(JSON, default=list)
    connected_apps: Mapped[list] = mapped_column(JSON, default=list)
    schedule: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)  # draft|active|paused|inactive
    supervisor_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    permissions: Mapped[dict] = mapped_column(JSON, default=dict)  # {allowed_actions:[], approval_required:[]}
    hourly_minutes_saved: Mapped[int] = mapped_column(Integer, default=6)  # minutes of human effort per run
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    department = relationship("Department")
    supervisor = relationship("User")


class Application(TenantMixin, Base):
    __tablename__ = "applications"
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(20), default="web")  # web|api|file|desktop
    base_url: Mapped[Optional[str]] = mapped_column(String(500))
    description: Mapped[Optional[str]] = mapped_column(Text)
    allowed_domains: Mapped[list] = mapped_column(JSON, default=list)
    credential_id: Mapped[Optional[str]] = mapped_column(ForeignKey("credentials.id", ondelete="SET NULL"))
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class Credential(TenantMixin, Base):
    """Secret vault entry. Secret is Fernet-encrypted at rest and never returned by the API."""
    __tablename__ = "credentials"
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(40), default="password")  # password|api_key|oauth_token|basic
    username: Mapped[Optional[str]] = mapped_column(String(200))
    encrypted_secret: Mapped[str] = mapped_column(Text)
    created_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class Integration(TenantMixin, Base):
    __tablename__ = "integrations"
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(40))  # imap|smtp|gmail|outlook|rest_api|llm|webapp
    name: Mapped[str] = mapped_column(String(120))
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    credential_id: Mapped[Optional[str]] = mapped_column(ForeignKey("credentials.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(20), default="not_configured")  # connected|error|not_configured
    status_message: Mapped[Optional[str]] = mapped_column(Text)
    last_checked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    last_synced_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class ApiKey(TenantMixin, Base):
    __tablename__ = "api_keys"
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    prefix: Mapped[str] = mapped_column(String(20))
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    scopes: Mapped[list] = mapped_column(JSON, default=list)
    created_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


# ---------------------------------------------------------------- workflows
class Workflow(TenantMixin, Base):
    __tablename__ = "workflows"
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[Optional[str]] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(40), default="general")
    digital_employee_id: Mapped[Optional[str]] = mapped_column(ForeignKey("digital_employees.id", ondelete="SET NULL"),
                                                               index=True)
    trigger_type: Mapped[str] = mapped_column(String(30), default="manual")
    trigger_config: Mapped[dict] = mapped_column(JSON, default=dict)
    input_params: Mapped[list] = mapped_column(JSON, default=list)
    output_params: Mapped[list] = mapped_column(JSON, default=list)
    retry_config: Mapped[dict] = mapped_column(JSON, default=lambda: {"max_retries": 1, "delay_seconds": 2})
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=600)
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)  # draft|active|paused|archived
    current_version_id: Mapped[Optional[str]] = mapped_column(String(36))
    webhook_token: Mapped[Optional[str]] = mapped_column(String(64), unique=True, index=True)
    next_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), index=True)
    template_key: Mapped[Optional[str]] = mapped_column(String(60))
    created_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    digital_employee = relationship("DigitalEmployee")


class WorkflowVersion(TimestampMixin, Base):
    __tablename__ = "workflow_versions"
    __table_args__ = (UniqueConstraint("workflow_id", "version"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    workflow_id: Mapped[str] = mapped_column(ForeignKey("workflows.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    graph: Mapped[dict] = mapped_column(JSON)  # {"nodes": [...], "edges": [...]} snapshot (React Flow shape)
    note: Mapped[Optional[str]] = mapped_column(String(300))
    created_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    nodes = relationship("WorkflowNode", cascade="all, delete-orphan", lazy="selectin")
    edges = relationship("WorkflowEdge", cascade="all, delete-orphan", lazy="selectin")


class WorkflowNode(Base):
    __tablename__ = "workflow_nodes"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    version_id: Mapped[str] = mapped_column(ForeignKey("workflow_versions.id", ondelete="CASCADE"), index=True)
    node_key: Mapped[str] = mapped_column(String(60))
    type: Mapped[str] = mapped_column(String(60))
    label: Mapped[str] = mapped_column(String(160), default="")
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    position_x: Mapped[float] = mapped_column(Float, default=0)
    position_y: Mapped[float] = mapped_column(Float, default=0)


class WorkflowEdge(Base):
    __tablename__ = "workflow_edges"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    version_id: Mapped[str] = mapped_column(ForeignKey("workflow_versions.id", ondelete="CASCADE"), index=True)
    edge_key: Mapped[str] = mapped_column(String(120))
    source_key: Mapped[str] = mapped_column(String(60))
    target_key: Mapped[str] = mapped_column(String(60))
    source_handle: Mapped[Optional[str]] = mapped_column(String(30))
    label: Mapped[Optional[str]] = mapped_column(String(80))


class WorkflowExecution(TenantMixin, Base):
    __tablename__ = "workflow_executions"
    __table_args__ = (Index("ix_exec_org_created", "org_id", "created_at"),)
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    workflow_id: Mapped[str] = mapped_column(ForeignKey("workflows.id", ondelete="CASCADE"), index=True)
    version_id: Mapped[str] = mapped_column(ForeignKey("workflow_versions.id"))
    digital_employee_id: Mapped[Optional[str]] = mapped_column(ForeignKey("digital_employees.id", ondelete="SET NULL"),
                                                               index=True)
    status: Mapped[str] = mapped_column(String(30), default="queued", index=True)
    trigger_type: Mapped[str] = mapped_column(String(30), default="manual")
    trigger_payload: Mapped[dict] = mapped_column(JSON, default=dict)
    state: Mapped[dict] = mapped_column(JSON, default=dict)  # durable engine state (node statuses, outputs)
    outputs: Mapped[dict] = mapped_column(JSON, default=dict)
    error: Mapped[Optional[str]] = mapped_column(Text)
    triggered_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    duration_ms: Mapped[Optional[int]] = mapped_column(Integer)
    workflow = relationship("Workflow")


class ExecutionLog(Base):
    __tablename__ = "execution_logs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    execution_id: Mapped[str] = mapped_column(ForeignKey("workflow_executions.id", ondelete="CASCADE"), index=True)
    node_key: Mapped[Optional[str]] = mapped_column(String(60))
    node_type: Mapped[Optional[str]] = mapped_column(String(60))
    level: Mapped[str] = mapped_column(String(10), default="info")
    status: Mapped[Optional[str]] = mapped_column(String(20))
    message: Mapped[str] = mapped_column(Text, default="")
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    duration_ms: Mapped[Optional[int]] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)


class AutomationTask(TenantMixin, Base):
    __tablename__ = "automation_tasks"
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(250))
    description: Mapped[Optional[str]] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="open", index=True)  # open|in_progress|done|cancelled
    priority: Mapped[str] = mapped_column(String(10), default="medium")
    assignee_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    digital_employee_id: Mapped[Optional[str]] = mapped_column(ForeignKey("digital_employees.id", ondelete="SET NULL"))
    execution_id: Mapped[Optional[str]] = mapped_column(ForeignKey("workflow_executions.id", ondelete="SET NULL"))
    related_type: Mapped[Optional[str]] = mapped_column(String(40))
    related_id: Mapped[Optional[str]] = mapped_column(String(36))
    due_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    assignee = relationship("User")


# ---------------------------------------------------------------- documents / OCR
class Document(TenantMixin, Base):
    __tablename__ = "documents"
    __table_args__ = (Index("ix_doc_org_sha", "org_id", "sha256"),)
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    filename: Mapped[str] = mapped_column(String(300))
    content_type: Mapped[str] = mapped_column(String(120))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(String(400))
    doc_type: Mapped[Optional[str]] = mapped_column(String(40), index=True)
    classification_confidence: Mapped[Optional[float]] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(20), default="uploaded", index=True)
    page_count: Mapped[int] = mapped_column(Integer, default=0)
    source: Mapped[str] = mapped_column(String(20), default="upload")  # upload|email|workflow
    email_id: Mapped[Optional[str]] = mapped_column(ForeignKey("emails.id", ondelete="SET NULL"))
    duplicate_of_id: Mapped[Optional[str]] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"))
    error: Mapped[Optional[str]] = mapped_column(Text)
    uploaded_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    fields = relationship("ExtractedField", cascade="all, delete-orphan", lazy="selectin",
                          order_by="ExtractedField.sort_order")


class OcrResult(TimestampMixin, Base):
    __tablename__ = "ocr_results"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    engine: Mapped[str] = mapped_column(String(60))
    full_text: Mapped[str] = mapped_column(Text, default="")
    pages: Mapped[list] = mapped_column(JSON, default=list)  # [{page,width,height,method,words:[{t,c,b}]}]
    tables: Mapped[list] = mapped_column(JSON, default=list)
    key_values: Mapped[list] = mapped_column(JSON, default=list)
    avg_confidence: Mapped[float] = mapped_column(Float, default=0)
    processing_ms: Mapped[int] = mapped_column(Integer, default=0)


class ExtractedField(TimestampMixin, Base):
    __tablename__ = "extracted_fields"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    key: Mapped[str] = mapped_column(String(60))
    label: Mapped[str] = mapped_column(String(120))
    value: Mapped[Optional[str]] = mapped_column(Text)
    original_value: Mapped[Optional[str]] = mapped_column(Text)
    confidence: Mapped[float] = mapped_column(Float, default=0)
    page: Mapped[Optional[int]] = mapped_column(Integer)
    bbox: Mapped[Optional[list]] = mapped_column(JSON)
    is_valid: Mapped[Optional[bool]] = mapped_column(Boolean)
    validation_message: Mapped[Optional[str]] = mapped_column(String(300))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    corrected_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    corrected_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class DocumentEvent(Base):
    """Document history (uploaded, processed, field corrected, reviewed...)."""
    __tablename__ = "document_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    event: Mapped[str] = mapped_column(String(60))
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    user_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


# ---------------------------------------------------------------- email
class Email(TenantMixin, Base):
    __tablename__ = "emails"
    __table_args__ = (UniqueConstraint("org_id", "message_id"),)
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    integration_id: Mapped[Optional[str]] = mapped_column(ForeignKey("integrations.id", ondelete="SET NULL"))
    message_id: Mapped[str] = mapped_column(String(400))
    from_addr: Mapped[str] = mapped_column(String(300), default="")
    from_name: Mapped[Optional[str]] = mapped_column(String(200))
    to_addrs: Mapped[list] = mapped_column(JSON, default=list)
    subject: Mapped[str] = mapped_column(String(500), default="")
    body_text: Mapped[str] = mapped_column(Text, default="")
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    intent: Mapped[Optional[str]] = mapped_column(String(40), index=True)
    category: Mapped[Optional[str]] = mapped_column(String(40))
    intent_confidence: Mapped[Optional[float]] = mapped_column(Float)
    is_urgent: Mapped[bool] = mapped_column(Boolean, default=False)
    routed_department_id: Mapped[Optional[str]] = mapped_column(ForeignKey("departments.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(20), default="new", index=True)  # new|processed|archived
    attachments: Mapped[list] = mapped_column(JSON, default=list)  # [{filename,content_type,size,document_id}]
    extracted: Mapped[dict] = mapped_column(JSON, default=dict)
    draft_reply: Mapped[Optional[str]] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(20), default="import")  # imap|import|gmail|outlook


class OutboundEmail(TenantMixin, Base):
    """Email drafts. Nothing is sent without an approval + a configured SMTP integration."""
    __tablename__ = "outbound_emails"
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    to_addrs: Mapped[list] = mapped_column(JSON, default=list)
    subject: Mapped[str] = mapped_column(String(500))
    body: Mapped[str] = mapped_column(Text)
    attachments: Mapped[list] = mapped_column(JSON, default=list)  # [{storage_key, filename}]
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft|approved|sent|failed|rejected
    in_reply_to_email_id: Mapped[Optional[str]] = mapped_column(ForeignKey("emails.id", ondelete="SET NULL"))
    execution_id: Mapped[Optional[str]] = mapped_column(ForeignKey("workflow_executions.id", ondelete="SET NULL"))
    error: Mapped[Optional[str]] = mapped_column(Text)
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


# ---------------------------------------------------------------- approvals / governance
class ApprovalPolicy(TenantMixin, Base):
    __tablename__ = "approval_policies"
    __table_args__ = (UniqueConstraint("org_id", "action"),)
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    action: Mapped[str] = mapped_column(String(60))  # email.send|db.post_invoice|http.request_write|browser.submit
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=True)
    approver_role: Mapped[str] = mapped_column(String(60), default="approver")
    amount_threshold: Mapped[Optional[float]] = mapped_column(Float)  # approval only above this amount
    description: Mapped[Optional[str]] = mapped_column(String(300))


class Approval(TenantMixin, Base):
    __tablename__ = "approvals"
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    execution_id: Mapped[Optional[str]] = mapped_column(ForeignKey("workflow_executions.id", ondelete="CASCADE"),
                                                        index=True)
    node_key: Mapped[Optional[str]] = mapped_column(String(60))
    title: Mapped[str] = mapped_column(String(250))
    description: Mapped[Optional[str]] = mapped_column(Text)
    action: Mapped[Optional[str]] = mapped_column(String(60))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    approver_role: Mapped[Optional[str]] = mapped_column(String(60))
    decided_by: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    comment: Mapped[Optional[str]] = mapped_column(Text)
    decider = relationship("User")


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_org_created", "org_id", "created_at"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    org_id: Mapped[Optional[str]] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    actor_type: Mapped[str] = mapped_column(String(20), default="user")  # user|bot|system|api|copilot
    actor_name: Mapped[Optional[str]] = mapped_column(String(200))
    action: Mapped[str] = mapped_column(String(80), index=True)
    entity_type: Mapped[Optional[str]] = mapped_column(String(60))
    entity_id: Mapped[Optional[str]] = mapped_column(String(36))
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    ip_address: Mapped[Optional[str]] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(250))
    body: Mapped[Optional[str]] = mapped_column(Text)
    link: Mapped[Optional[str]] = mapped_column(String(300))
    level: Mapped[str] = mapped_column(String(10), default="info")
    read_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class UsageMetric(Base):
    __tablename__ = "usage_metrics"
    __table_args__ = (UniqueConstraint("org_id", "period", "metric"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    period: Mapped[str] = mapped_column(String(7))  # YYYY-MM
    metric: Mapped[str] = mapped_column(String(40))
    value: Mapped[int] = mapped_column(Integer, default=0)


# ---------------------------------------------------------------- business records written by bots
class VendorInvoice(TenantMixin, Base):
    """Accounts-payable ledger ('accounts system') that the invoice workflow updates after approval."""
    __tablename__ = "vendor_invoices"
    __table_args__ = (Index("ix_inv_org_number", "org_id", "invoice_number", "vendor_gstin"),)
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    document_id: Mapped[Optional[str]] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"))
    execution_id: Mapped[Optional[str]] = mapped_column(ForeignKey("workflow_executions.id", ondelete="SET NULL"))
    invoice_number: Mapped[str] = mapped_column(String(80))
    invoice_date: Mapped[Optional[str]] = mapped_column(String(20))
    vendor_name: Mapped[Optional[str]] = mapped_column(String(250))
    vendor_gstin: Mapped[Optional[str]] = mapped_column(String(15))
    buyer_gstin: Mapped[Optional[str]] = mapped_column(String(15))
    subtotal: Mapped[Optional[float]] = mapped_column(Numeric(14, 2))
    tax_amount: Mapped[Optional[float]] = mapped_column(Numeric(14, 2))
    total_amount: Mapped[Optional[float]] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    status: Mapped[str] = mapped_column(String(20), default="posted")  # posted|rejected
    confirmation_ref: Mapped[Optional[str]] = mapped_column(String(40))


class Lead(TenantMixin, Base):
    """Built-in CRM lead table."""
    __tablename__ = "leads"
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[Optional[str]] = mapped_column(String(255), index=True)
    phone: Mapped[Optional[str]] = mapped_column(String(40))
    company: Mapped[Optional[str]] = mapped_column(String(200))
    requirement: Mapped[Optional[str]] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(40), default="email")
    source_email_id: Mapped[Optional[str]] = mapped_column(ForeignKey("emails.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(20), default="new")
    score: Mapped[int] = mapped_column(Integer, default=0)
    assigned_to: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    execution_id: Mapped[Optional[str]] = mapped_column(ForeignKey("workflow_executions.id", ondelete="SET NULL"))
    assignee = relationship("User")


class Report(TenantMixin, Base):
    __tablename__ = "reports"
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(40), default="mis")
    storage_key: Mapped[str] = mapped_column(String(400))
    filename: Mapped[str] = mapped_column(String(200))
    summary: Mapped[dict] = mapped_column(JSON, default=dict)
    execution_id: Mapped[Optional[str]] = mapped_column(ForeignKey("workflow_executions.id", ondelete="SET NULL"))


class CopilotMessage(Base):
    __tablename__ = "copilot_messages"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(20))  # user|assistant
    content: Mapped[str] = mapped_column(Text)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
