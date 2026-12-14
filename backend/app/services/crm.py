"""Tenant-scoped CRM queries. Every function takes the request Ctx and filters by ctx.tenant_id
explicitly (RLS in Postgres is a second, independent layer)."""
import re
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import Select, or_, select

from ..deps import Ctx
from ..models import Activity, Contact, Lead, Membership, Opportunity, User

STATUS_WEIGHT = {"new": 5, "contacted": 10, "qualified": 20, "proposal": 25, "negotiation": 30, "won": 30, "lost": 0}
PRIORITY_WEIGHT = {"low": 0, "medium": 8, "high": 15}
GOOD_SOURCES = {"referral": 15, "website": 10, "inbound": 10, "linkedin": 8, "event": 8}


def now() -> datetime:
    return datetime.now(timezone.utc)


def norm_phone(p: str | None) -> str | None:
    if not p:
        return None
    digits = re.sub(r"\D", "", p)
    return digits[-10:] if len(digits) >= 10 else digits or None


def score_lead(lead: Lead, contact: Contact | None) -> int:
    """Transparent rule-based score (0-100). Explainable beats clever for an MVP."""
    s = STATUS_WEIGHT.get(lead.status, 0) + PRIORITY_WEIGHT.get(lead.priority, 0)
    s += GOOD_SOURCES.get((lead.source or "").strip().lower(), 3)
    v = float(lead.estimated_value or 0)
    s += 20 if v >= 100000 else 14 if v >= 50000 else 8 if v >= 10000 else 3 if v > 0 else 0
    if contact and contact.email:
        s += 5
    if contact and contact.phone:
        s += 5
    if lead.requirement:
        s += 5
    if lead.last_contacted_at and now() - lead.last_contacted_at > timedelta(days=14):
        s -= 10
    if lead.status == "lost":
        s = min(s, 5)
    return max(0, min(100, s))


def member_ids(ctx: Ctx) -> set[uuid.UUID]:
    return set(ctx.db.scalars(select(Membership.user_id).where(Membership.tenant_id == ctx.tenant_id, Membership.status == "active")))


def check_assignee(ctx: Ctx, user_id: uuid.UUID | None) -> None:
    if user_id is None:
        return
    if user_id not in member_ids(ctx):
        raise HTTPException(422, "Assignee is not a member of this workspace")
    if not ctx.sees_all and user_id != ctx.user.id:
        raise HTTPException(403, "Sales reps can only assign records to themselves")


def lead_query(ctx: Ctx) -> Select:
    q = select(Lead).where(Lead.tenant_id == ctx.tenant_id, Lead.deleted_at.is_(None))
    if not ctx.sees_all:
        q = q.where(or_(Lead.assigned_to == ctx.user.id, Lead.created_by == ctx.user.id))
    return q


def get_lead(ctx: Ctx, lead_id: uuid.UUID) -> Lead:
    lead = ctx.db.scalar(lead_query(ctx).where(Lead.id == lead_id))
    if not lead:
        raise HTTPException(404, "Lead not found")
    return lead


def opp_query(ctx: Ctx) -> Select:
    q = select(Opportunity).where(Opportunity.tenant_id == ctx.tenant_id, Opportunity.deleted_at.is_(None))
    if not ctx.sees_all:
        q = q.where(Opportunity.owner_id == ctx.user.id)
    return q


def activity_query(ctx: Ctx) -> Select:
    q = select(Activity).where(Activity.tenant_id == ctx.tenant_id)
    if not ctx.sees_all:
        q = q.where(or_(Activity.assigned_to == ctx.user.id, Activity.created_by == ctx.user.id))
    return q


def names(ctx: Ctx) -> dict[uuid.UUID, str]:
    rows = ctx.db.execute(
        select(User.id, User.full_name).join(Membership, Membership.user_id == User.id).where(Membership.tenant_id == ctx.tenant_id)
    ).all()
    return {i: n for i, n in rows}


def find_duplicates(ctx: Ctx, email: str | None, phone: str | None, exclude_lead: uuid.UUID | None = None) -> list[uuid.UUID]:
    conds = []
    if email:
        conds.append(Contact.email == email.lower())
    p = norm_phone(phone)
    if p:
        conds.append(Contact.phone.like(f"%{p}"))
    if not conds:
        return []
    q = (
        select(Lead.id)
        .join(Contact, Contact.id == Lead.contact_id)
        .where(Lead.tenant_id == ctx.tenant_id, Lead.deleted_at.is_(None), or_(*conds))
    )
    if exclude_lead:
        q = q.where(Lead.id != exclude_lead)
    return list(ctx.db.scalars(q.limit(5)))


def serialize_lead(ctx: Ctx, lead: Lead, name_map: dict | None = None, contacts: dict | None = None, with_dupes: bool = False) -> dict:
    name_map = name_map if name_map is not None else names(ctx)
    contact = None
    if lead.contact_id:
        contact = contacts.get(lead.contact_id) if contacts is not None else ctx.db.get(Contact, lead.contact_id)
    d = {c: getattr(lead, c) for c in (
        "id", "title", "contact_id", "source", "industry", "requirement", "budget_range", "status", "priority",
        "score", "assigned_to", "estimated_value", "next_follow_up_at", "last_contacted_at", "lost_reason",
        "created_at", "updated_at",
    )}
    d["contact"] = contact
    d["assignee_name"] = name_map.get(lead.assigned_to) if lead.assigned_to else None
    d["duplicate_of"] = find_duplicates(ctx, contact.email, contact.phone, lead.id) if (with_dupes and contact) else []
    return d


def money(v) -> float:
    return float(v or Decimal(0))
