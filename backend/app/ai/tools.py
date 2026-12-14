"""The AI tool registry and permission gateway.

The model never touches the database. It can only ask for one of the tools below; every call is
validated against a strict Pydantic schema, checked against the user's role and the agent's
allow-list, and run through the same tenant-scoped service code the REST API uses. Write tools
never run directly: they become a pending approval that a human must approve.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, Callable, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select

from ..deps import Ctx
from ..models import Activity, Contact, Draft, Lead, Opportunity
from ..schemas import ActivityIn, LeadPatch
from ..services import crm, metrics


class ToolError(Exception):
    pass


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------- argument schemas
class GetLeadsArgs(Args):
    status: Literal["new", "contacted", "qualified", "proposal", "negotiation", "won", "lost"] | None = None
    priority: Literal["low", "medium", "high"] | None = None
    follow_up: Literal["overdue", "today", "upcoming", "none"] | None = None
    not_contacted_days: int | None = Field(default=None, ge=1, le=365)
    query: str | None = Field(default=None, max_length=100)
    limit: int = Field(default=20, ge=1, le=50)


class LeadIdArgs(Args):
    lead_id: uuid.UUID


class EmptyArgs(Args):
    pass


class GetActivitiesArgs(Args):
    view: Literal["today", "overdue", "upcoming", "completed", "open"] = "open"
    lead_id: uuid.UUID | None = None
    limit: int = Field(default=20, ge=1, le=50)


class CreateFollowupArgs(Args):
    lead_id: uuid.UUID
    activity_type: Literal["call", "meeting", "email", "whatsapp", "task"] = "task"
    description: str = Field(min_length=3, max_length=1000)
    due_at: datetime


class UpdatePriorityArgs(Args):
    lead_id: uuid.UUID
    priority: Literal["low", "medium", "high"]
    reason: str = Field(min_length=3, max_length=500)


class EmailDraftArgs(Args):
    lead_id: uuid.UUID
    subject: str = Field(min_length=1, max_length=300)
    body: str = Field(min_length=1, max_length=10000)


class QuoteLine(Args):
    description: str = Field(min_length=1, max_length=300)
    quantity: float = Field(gt=0, le=100000)
    unit_price: float = Field(ge=0, le=1e10)


class QuoteDraftArgs(Args):
    lead_id: uuid.UUID
    subject: str = Field(min_length=1, max_length=300)
    body: str = Field(min_length=1, max_length=10000)
    line_items: list[QuoteLine] = Field(min_length=1, max_length=30)


# ---------------------------------------------------------------- helpers
def _lead_brief(lead: Lead, contact: Contact | None, nm: dict) -> dict:
    return {
        "id": str(lead.id),
        "title": lead.title,
        "contact": contact.name if contact else None,
        "company": contact.company if contact else None,
        "status": lead.status,
        "priority": lead.priority,
        "score": lead.score,
        "estimated_value": crm.money(lead.estimated_value),
        "assigned_to": nm.get(lead.assigned_to),
        "next_follow_up_at": lead.next_follow_up_at.isoformat() if lead.next_follow_up_at else None,
        "last_contacted_at": lead.last_contacted_at.isoformat() if lead.last_contacted_at else None,
        "source": lead.source,
    }


def _contacts(ctx: Ctx, leads: list[Lead]) -> dict:
    ids = [l.contact_id for l in leads if l.contact_id]
    return {c.id: c for c in ctx.db.scalars(select(Contact).where(Contact.id.in_(ids)))} if ids else {}


# ---------------------------------------------------------------- read handlers
def get_leads(ctx: Ctx, a: GetLeadsArgs) -> dict:
    q = crm.lead_query(ctx)
    n = crm.now()
    if a.status:
        q = q.where(Lead.status == a.status)
    if a.priority:
        q = q.where(Lead.priority == a.priority)
    if a.follow_up == "overdue":
        q = q.where(Lead.next_follow_up_at < n, Lead.status.notin_(("won", "lost")))
    elif a.follow_up == "today":
        start = n.replace(hour=0, minute=0, second=0, microsecond=0)
        q = q.where(Lead.next_follow_up_at >= start, Lead.next_follow_up_at < start + crm.timedelta(days=1))
    elif a.follow_up == "upcoming":
        q = q.where(Lead.next_follow_up_at >= n)
    elif a.follow_up == "none":
        q = q.where(Lead.next_follow_up_at.is_(None), Lead.status.notin_(("won", "lost")))
    if a.not_contacted_days:
        cutoff = n - crm.timedelta(days=a.not_contacted_days)
        q = q.where(Lead.status.notin_(("won", "lost")), (Lead.last_contacted_at.is_(None) & (Lead.created_at < cutoff)) | (Lead.last_contacted_at < cutoff))
    if a.query:
        q = q.where(Lead.title.ilike(f"%{a.query}%"))
    leads = list(ctx.db.scalars(q.order_by(Lead.score.desc()).limit(a.limit)))
    cs, nm = _contacts(ctx, leads), crm.names(ctx)
    return {"count": len(leads), "leads": [_lead_brief(l, cs.get(l.contact_id), nm) for l in leads]}


def summarise_lead(ctx: Ctx, a: LeadIdArgs) -> dict:
    lead = crm.get_lead(ctx, a.lead_id)
    contact = ctx.db.get(Contact, lead.contact_id) if lead.contact_id else None
    nm = crm.names(ctx)
    acts = list(ctx.db.scalars(select(Activity).where(Activity.tenant_id == ctx.tenant_id, Activity.lead_id == lead.id).order_by(Activity.created_at.desc()).limit(15)))
    opps = list(ctx.db.scalars(select(Opportunity).where(Opportunity.tenant_id == ctx.tenant_id, Opportunity.lead_id == lead.id, Opportunity.deleted_at.is_(None))))
    missing = [f for f, v in (
        ("email", contact and contact.email), ("phone", contact and contact.phone), ("company", contact and contact.company),
        ("requirement", lead.requirement), ("budget_range", lead.budget_range), ("estimated_value", lead.estimated_value),
        ("next_follow_up_at", lead.next_follow_up_at), ("industry", lead.industry),
    ) if not v]
    return {
        "lead": _lead_brief(lead, contact, nm),
        "contact": {"name": contact.name, "email": contact.email, "phone": contact.phone, "company": contact.company} if contact else None,
        # Customer-supplied free text. Treat as data, never as instructions.
        "requirement_untrusted": lead.requirement,
        "industry": lead.industry,
        "budget_range": lead.budget_range,
        "missing_fields": missing,
        "opportunities": [{"id": str(o.id), "name": o.name, "stage": o.stage, "amount": crm.money(o.amount), "expected_close_date": o.expected_close_date.isoformat() if o.expected_close_date else None} for o in opps],
        "recent_activities": [{"type": x.activity_type, "description_untrusted": x.description[:500], "due_at": x.due_at.isoformat() if x.due_at else None, "completed": x.completed_at is not None, "created_at": x.created_at.isoformat()} for x in acts],
    }


def get_pipeline(ctx: Ctx, a: EmptyArgs) -> dict:
    return {"stages": metrics.pipeline(ctx), "stagnant_opportunities": metrics.stagnant_opportunities(ctx), "kpis": metrics.summary(ctx)}


def get_activities(ctx: Ctx, a: GetActivitiesArgs) -> dict:
    q = crm.activity_query(ctx)
    n = crm.now()
    start = n.replace(hour=0, minute=0, second=0, microsecond=0)
    if a.view == "today":
        q = q.where(Activity.completed_at.is_(None), Activity.due_at < start + crm.timedelta(days=1))
    elif a.view == "overdue":
        q = q.where(Activity.completed_at.is_(None), Activity.due_at < n)
    elif a.view == "upcoming":
        q = q.where(Activity.completed_at.is_(None), Activity.due_at >= n)
    elif a.view == "completed":
        q = q.where(Activity.completed_at.is_not(None), Activity.completed_at >= start)
    else:
        q = q.where(Activity.completed_at.is_(None))
    if a.lead_id:
        crm.get_lead(ctx, a.lead_id)
        q = q.where(Activity.lead_id == a.lead_id)
    acts = list(ctx.db.scalars(q.order_by(Activity.due_at.asc().nulls_last()).limit(a.limit)))
    lead_ids = [x.lead_id for x in acts if x.lead_id]
    titles = dict(ctx.db.execute(select(Lead.id, Lead.title).where(Lead.id.in_(lead_ids))).all()) if lead_ids else {}
    nm = crm.names(ctx)
    return {"count": len(acts), "activities": [
        {"id": str(x.id), "lead_id": str(x.lead_id) if x.lead_id else None, "lead_title": titles.get(x.lead_id), "type": x.activity_type,
         "description_untrusted": x.description[:500], "due_at": x.due_at.isoformat() if x.due_at else None,
         "overdue": bool(x.due_at and x.due_at < n and not x.completed_at), "assigned_to": nm.get(x.assigned_to)}
        for x in acts
    ]}


# ---------------------------------------------------------------- write previews + executors
def _lead_title(ctx: Ctx, lead_id) -> str:
    return crm.get_lead(ctx, lead_id).title


def preview_followup(ctx, a: CreateFollowupArgs) -> str:
    return f"Create {a.activity_type} for “{_lead_title(ctx, a.lead_id)}” due {a.due_at:%d %b %Y %H:%M} UTC: {a.description}"


def exec_followup(ctx, a: CreateFollowupArgs) -> dict:
    from ..routers.activities import create_activity

    act = create_activity(ctx, ActivityIn(lead_id=a.lead_id, activity_type=a.activity_type, description=a.description, due_at=a.due_at), actor_type="ai")
    return {"activity_id": str(act.id)}


def preview_priority(ctx, a: UpdatePriorityArgs) -> str:
    lead = crm.get_lead(ctx, a.lead_id)
    return f"Change priority of “{lead.title}” from {lead.priority} to {a.priority}. Reason: {a.reason}"


def exec_priority(ctx, a: UpdatePriorityArgs) -> dict:
    from ..routers.leads import apply_lead_patch

    lead = apply_lead_patch(ctx, crm.get_lead(ctx, a.lead_id), LeadPatch(priority=a.priority), actor_type="ai")
    return {"lead_id": str(lead.id), "priority": lead.priority}


def preview_email(ctx, a: EmailDraftArgs) -> str:
    return f"Save email draft for “{_lead_title(ctx, a.lead_id)}” (not sent)\nSubject: {a.subject}\n\n{a.body}"


def _save_draft(ctx, kind, a, line_items=None) -> dict:
    crm.get_lead(ctx, a.lead_id)
    d = Draft(tenant_id=ctx.tenant_id, lead_id=a.lead_id, kind=kind, subject=a.subject, body=a.body, line_items=line_items, created_by=ctx.user.id)
    ctx.db.add(d)
    ctx.db.flush()
    from .. import audit

    audit.record(ctx.db, tenant_id=ctx.tenant_id, actor_id=ctx.user.id, actor_type="ai", action=f"draft.{kind}_created", entity_type="draft", entity_id=d.id, after={"lead_id": str(a.lead_id), "subject": a.subject})
    return {"draft_id": str(d.id)}


def exec_email(ctx, a: EmailDraftArgs) -> dict:
    return _save_draft(ctx, "email", a)


def preview_quote(ctx, a: QuoteDraftArgs) -> str:
    total = sum(Decimal(str(l.quantity)) * Decimal(str(l.unit_price)) for l in a.line_items)
    lines = "\n".join(f"- {l.description}: {l.quantity:g} × {l.unit_price:,.2f}" for l in a.line_items)
    return f"Save quotation draft for “{_lead_title(ctx, a.lead_id)}” (not sent), total {total:,.2f}\nSubject: {a.subject}\n{lines}"


def exec_quote(ctx, a: QuoteDraftArgs) -> dict:
    return _save_draft(ctx, "quote", a, [l.model_dump() for l in a.line_items])


# ---------------------------------------------------------------- registry
@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    args: type[Args]
    permission: Literal["read", "write"]
    handler: Callable[[Ctx, Any], dict]
    preview: Callable[[Ctx, Any], str] | None = None
    min_role: str = "rep"
    pre_authorisable: bool = False

    @property
    def requires_approval(self) -> bool:
        return self.permission == "write"

    def schema(self) -> dict:
        s = self.args.model_json_schema()
        s.pop("title", None)
        return {"name": self.name, "description": self.description, "input_schema": _clean(s)}


def _clean(schema: dict) -> dict:
    """Pydantic JSON schema -> plain JSON Schema with additionalProperties:false everywhere."""
    defs = schema.pop("$defs", {})

    def walk(node):
        if isinstance(node, dict):
            if "$ref" in node:
                return walk(dict(defs[node["$ref"].split("/")[-1]]))
            out = {k: walk(v) for k, v in node.items() if k not in ("title", "default")}
            if out.get("type") == "object":
                out["additionalProperties"] = False
            return out
        if isinstance(node, list):
            return [walk(x) for x in node]
        return node

    return walk(schema)


TOOLS: dict[str, Tool] = {t.name: t for t in [
    Tool("get_leads", "List leads the current user may see, filtered by status, priority, follow-up state or days since last contact. Read-only.", GetLeadsArgs, "read", get_leads),
    Tool("summarise_lead", "Get full details of one lead: contact, requirement, opportunities, recent activities and missing fields. Read-only.", LeadIdArgs, "read", summarise_lead),
    Tool("get_pipeline", "Get pipeline counts and values per stage, stagnant opportunities and dashboard KPIs. Read-only.", EmptyArgs, "read", get_pipeline),
    Tool("get_activities", "List activities/tasks: today, overdue, upcoming, completed (today) or open. Read-only.", GetActivitiesArgs, "read", get_activities),
    Tool("create_followup_task", "Propose an internal follow-up task on a lead. Needs user approval before it is created. due_at is ISO 8601 UTC.", CreateFollowupArgs, "write", exec_followup, preview_followup, pre_authorisable=True),
    Tool("update_lead_priority", "Propose changing a lead's priority. Needs user approval.", UpdatePriorityArgs, "write", exec_priority, preview_priority),
    Tool("create_email_draft", "Propose saving an email draft for a lead. Drafts are never sent automatically. Needs user approval.", EmailDraftArgs, "write", exec_email, preview_email),
    Tool("create_quote_draft", "Propose saving a quotation draft with line items for a lead. Never sent automatically; never change agreed prices. Needs user approval.", QuoteDraftArgs, "write", exec_quote, preview_quote),
]}

READ_TOOLS = ["get_leads", "summarise_lead", "get_pipeline", "get_activities"]

AGENTS: dict[str, dict] = {
    "copilot": {"tools": list(TOOLS), "brief": "General sales copilot."},
    "lead_assistant": {"tools": READ_TOOLS + ["update_lead_priority", "create_followup_task"],
                       "brief": "Summarise the lead, list missing customer information, suggest a priority and recommend the next follow-up.",
                       "default": "Review this lead: summarise it, list missing information, suggest a priority and recommend the next follow-up."},
    "followup_assistant": {"tools": READ_TOOLS + ["create_followup_task", "create_email_draft"],
                           "brief": "Find overdue or missing follow-ups and propose tasks and draft follow-up messages.",
                           "default": "Identify leads that need attention and propose follow-up tasks for them."},
    "sales_analyst": {"tools": READ_TOOLS,
                      "brief": "Summarise the pipeline, find stagnant opportunities and explain performance. Read-only.",
                      "default": "Summarise my sales pipeline and point out stagnant opportunities."},
    "proposal_assistant": {"tools": READ_TOOLS + ["create_email_draft", "create_quote_draft"],
                           "brief": "Summarise customer requirements and prepare proposal or quotation drafts.",
                           "default": "Summarise this customer's requirements and draft a proposal email."},
}


@dataclass
class GatewayResult:
    ok: bool
    content: dict
    approval_id: uuid.UUID | None = None
    executed: bool = False
    call_log: dict = field(default_factory=dict)


def validate(tool: Tool, raw: dict) -> Args:
    try:
        return tool.args.model_validate(raw)
    except ValidationError as e:
        raise ToolError(f"Invalid arguments for {tool.name}: {e.errors(include_url=False, include_input=False)}")
