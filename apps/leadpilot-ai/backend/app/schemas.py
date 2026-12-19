import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

Role = Literal["owner", "admin", "manager", "rep"]
InvitableRole = Literal["admin", "manager", "rep"]
LeadStatus = Literal["new", "contacted", "qualified", "proposal", "negotiation", "won", "lost"]
Stage = LeadStatus
Priority = Literal["low", "medium", "high"]
ActivityType = Literal["call", "meeting", "email", "whatsapp", "task", "note"]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------- auth
class RegisterIn(BaseModel):
    full_name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    password: str = Field(min_length=8, max_length=200)
    workspace_name: str | None = Field(default=None, max_length=200)
    invite_token: str | None = None


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=200)


class RefreshIn(BaseModel):
    refresh_token: str


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class PasswordResetRequestIn(BaseModel):
    email: EmailStr


class PasswordResetConfirmIn(BaseModel):
    token: str
    new_password: str = Field(min_length=8, max_length=200)


class UserOut(ORM):
    id: uuid.UUID
    full_name: str
    email: str
    created_at: datetime


class WorkspaceOut(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    role: Role


class MeOut(BaseModel):
    user: UserOut
    workspaces: list[WorkspaceOut]


# ---------------------------------------------------------------- workspaces
class WorkspaceIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class MemberOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    full_name: str
    email: str
    role: Role
    status: str


class InviteIn(BaseModel):
    email: EmailStr
    role: InvitableRole = "rep"


class InviteOut(BaseModel):
    status: Literal["added", "invited"]
    member: MemberOut | None = None
    invite_token: str | None = None  # dev only: in production this is emailed


class RoleChangeIn(BaseModel):
    role: Role


# ---------------------------------------------------------------- contacts
class ContactIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=50)
    company: str | None = Field(default=None, max_length=200)


class ContactPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=50)
    company: str | None = Field(default=None, max_length=200)


class ContactOut(ORM):
    id: uuid.UUID
    name: str
    email: str | None
    phone: str | None
    company: str | None
    created_at: datetime


# ---------------------------------------------------------------- leads
class LeadIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    contact_id: uuid.UUID | None = None
    contact_name: str | None = Field(default=None, max_length=200)
    business_name: str | None = Field(default=None, max_length=200)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=50)
    source: str | None = Field(default=None, max_length=80)
    industry: str | None = Field(default=None, max_length=120)
    requirement: str | None = Field(default=None, max_length=5000)
    budget_range: str | None = Field(default=None, max_length=80)
    status: LeadStatus = "new"
    priority: Priority = "medium"
    assigned_to: uuid.UUID | None = None
    estimated_value: Decimal | None = Field(default=None, ge=0, le=Decimal("999999999999"))
    next_follow_up_at: datetime | None = None


class LeadPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    source: str | None = Field(default=None, max_length=80)
    industry: str | None = Field(default=None, max_length=120)
    requirement: str | None = Field(default=None, max_length=5000)
    budget_range: str | None = Field(default=None, max_length=80)
    status: LeadStatus | None = None
    priority: Priority | None = None
    assigned_to: uuid.UUID | None = None
    estimated_value: Decimal | None = Field(default=None, ge=0, le=Decimal("999999999999"))
    next_follow_up_at: datetime | None = None
    lost_reason: str | None = Field(default=None, max_length=300)
    contact_name: str | None = Field(default=None, max_length=200)
    business_name: str | None = Field(default=None, max_length=200)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=50)


class LeadOut(ORM):
    id: uuid.UUID
    title: str
    contact_id: uuid.UUID | None
    contact: ContactOut | None = None
    source: str | None
    industry: str | None
    requirement: str | None
    budget_range: str | None
    status: str
    priority: str
    score: int
    assigned_to: uuid.UUID | None
    assignee_name: str | None = None
    estimated_value: Decimal | None
    next_follow_up_at: datetime | None
    last_contacted_at: datetime | None
    lost_reason: str | None
    created_at: datetime
    updated_at: datetime
    duplicate_of: list[uuid.UUID] = []


class LeadPage(BaseModel):
    items: list[LeadOut]
    total: int


class ImportResult(BaseModel):
    created: int
    skipped_duplicates: int
    errors: list[str]


# ---------------------------------------------------------------- opportunities
class OpportunityIn(BaseModel):
    name: str = Field(min_length=1, max_length=300)
    lead_id: uuid.UUID | None = None
    stage: Stage = "new"
    amount: Decimal = Field(default=Decimal(0), ge=0, le=Decimal("999999999999"))
    expected_close_date: date | None = None
    owner_id: uuid.UUID | None = None


class OpportunityPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=300)
    amount: Decimal | None = Field(default=None, ge=0, le=Decimal("999999999999"))
    expected_close_date: date | None = None
    owner_id: uuid.UUID | None = None
    win_loss_reason: str | None = Field(default=None, max_length=300)


class StageIn(BaseModel):
    stage: Stage
    win_loss_reason: str | None = Field(default=None, max_length=300)


class OpportunityOut(ORM):
    id: uuid.UUID
    lead_id: uuid.UUID | None
    lead_title: str | None = None
    name: str
    stage: str
    amount: Decimal
    expected_close_date: date | None
    owner_id: uuid.UUID | None
    owner_name: str | None = None
    win_loss_reason: str | None
    stage_changed_at: datetime
    created_at: datetime


# ---------------------------------------------------------------- activities
class ActivityIn(BaseModel):
    lead_id: uuid.UUID | None = None
    activity_type: ActivityType
    description: str = Field(min_length=1, max_length=5000)
    due_at: datetime | None = None
    assigned_to: uuid.UUID | None = None
    completed: bool = False


class ActivityPatch(BaseModel):
    activity_type: ActivityType | None = None
    description: str | None = Field(default=None, min_length=1, max_length=5000)
    due_at: datetime | None = None
    assigned_to: uuid.UUID | None = None


class ActivityOut(ORM):
    id: uuid.UUID
    lead_id: uuid.UUID | None
    lead_title: str | None = None
    activity_type: str
    description: str
    due_at: datetime | None
    completed_at: datetime | None
    assigned_to: uuid.UUID | None
    assignee_name: str | None = None
    created_by: uuid.UUID | None
    created_at: datetime


# ---------------------------------------------------------------- AI
class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=20000)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    history: list[ChatTurn] = Field(default_factory=list, max_length=20)
    lead_id: uuid.UUID | None = None  # optional context selector


class AgentRunIn(BaseModel):
    agent_type: Literal["lead_assistant", "followup_assistant", "sales_analyst", "proposal_assistant"]
    instruction: str | None = Field(default=None, max_length=4000)
    lead_id: uuid.UUID | None = None


class ApprovalOut(ORM):
    id: uuid.UUID
    agent_run_id: uuid.UUID
    action_name: str
    arguments: dict
    preview: str
    status: str
    approved_by: uuid.UUID | None
    result: dict | None
    expires_at: datetime
    decided_at: datetime | None
    created_at: datetime


class ChatOut(BaseModel):
    run_id: uuid.UUID
    reply: str
    tool_calls: list[dict]
    proposed_actions: list[ApprovalOut]
    provider: str


class AgentRunOut(ORM):
    id: uuid.UUID
    user_id: uuid.UUID
    agent_type: str
    status: str
    input_summary: str
    result_summary: str | None
    tool_calls: list | None
    created_at: datetime


class DraftOut(ORM):
    id: uuid.UUID
    lead_id: uuid.UUID | None
    kind: str
    subject: str
    body: str
    line_items: list | None
    created_at: datetime


class AuditOut(ORM):
    id: uuid.UUID
    actor_id: uuid.UUID | None
    actor_type: str
    action: str
    entity_type: str
    entity_id: uuid.UUID | None
    before_data: dict | None
    after_data: dict | None
    created_at: datetime
