import csv
import io
import uuid
from datetime import datetime
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import func, or_, select

from .. import audit
from ..deps import Ctx, get_ctx
from ..models import Activity, AuditLog, Contact, Lead
from ..schemas import ActivityOut, AuditOut, ImportResult, LeadIn, LeadOut, LeadPage, LeadPatch
from ..services import crm

router = APIRouter(prefix="/leads", tags=["leads"])

SORTS = {
    "created_at": Lead.created_at.desc(),
    "score": Lead.score.desc(),
    "next_follow_up_at": Lead.next_follow_up_at.asc().nulls_last(),
    "value": Lead.estimated_value.desc().nulls_last(),
}


def _upsert_contact(ctx: Ctx, lead: Lead | None, name, business, email, phone) -> Contact | None:
    if not any([name, business, email, phone]):
        return ctx.db.get(Contact, lead.contact_id) if lead and lead.contact_id else None
    c = ctx.db.get(Contact, lead.contact_id) if lead and lead.contact_id else None
    if c is None:
        c = Contact(tenant_id=ctx.tenant_id, name=(name or business or email or phone))
        ctx.db.add(c)
    if name:
        c.name = name
    if business is not None:
        c.company = business
    if email is not None:
        c.email = email.lower()
    if phone is not None:
        c.phone = phone
    ctx.db.flush()
    return c


def create_lead(ctx: Ctx, body: LeadIn, actor_type: str = "user") -> Lead:
    crm.check_assignee(ctx, body.assigned_to)
    contact = None
    if body.contact_id:
        contact = ctx.db.scalar(select(Contact).where(Contact.id == body.contact_id, Contact.tenant_id == ctx.tenant_id))
        if not contact:
            raise HTTPException(404, "Contact not found")
    else:
        contact = _upsert_contact(ctx, None, body.contact_name, body.business_name, body.email, body.phone)
    lead = Lead(
        tenant_id=ctx.tenant_id,
        contact_id=contact.id if contact else None,
        title=body.title,
        source=body.source,
        industry=body.industry,
        requirement=body.requirement,
        budget_range=body.budget_range,
        status=body.status,
        priority=body.priority,
        assigned_to=body.assigned_to or ctx.user.id,
        created_by=ctx.user.id,
        estimated_value=body.estimated_value,
        next_follow_up_at=body.next_follow_up_at,
    )
    lead.score = crm.score_lead(lead, contact)
    ctx.db.add(lead)
    ctx.db.flush()
    audit.record(ctx.db, tenant_id=ctx.tenant_id, actor_id=ctx.user.id, actor_type=actor_type, action="lead.created", entity_type="lead", entity_id=lead.id, after=audit.snapshot(lead))
    return lead


@router.post("", response_model=LeadOut, status_code=201)
def create(body: LeadIn, ctx: Ctx = Depends(get_ctx)):
    lead = create_lead(ctx, body)
    ctx.db.commit()
    return crm.serialize_lead(ctx, lead, with_dupes=True)


@router.get("", response_model=LeadPage)
def list_leads(
    ctx: Ctx = Depends(get_ctx),
    q: str | None = Query(default=None, max_length=200),
    status: str | None = None,
    priority: str | None = None,
    source: str | None = None,
    assigned_to: uuid.UUID | None = None,
    follow_up: str | None = Query(default=None, pattern="^(overdue|today|upcoming|none)$"),
    sort: str = Query(default="created_at", pattern="^(created_at|score|next_follow_up_at|value)$"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    query = crm.lead_query(ctx).outerjoin(Contact, Contact.id == Lead.contact_id)
    if q:
        like = f"%{q.lower()}%"
        query = query.where(or_(func.lower(Lead.title).like(like), func.lower(Contact.name).like(like), func.lower(Contact.company).like(like), func.lower(Contact.email).like(like), Contact.phone.like(like)))
    if status:
        query = query.where(Lead.status.in_(status.split(",")))
    if priority:
        query = query.where(Lead.priority == priority)
    if source:
        query = query.where(Lead.source == source)
    if assigned_to:
        query = query.where(Lead.assigned_to == assigned_to)
    n = crm.now()
    if follow_up == "overdue":
        query = query.where(Lead.next_follow_up_at < n, Lead.status.notin_(("won", "lost")))
    elif follow_up == "today":
        start = n.replace(hour=0, minute=0, second=0, microsecond=0)
        query = query.where(Lead.next_follow_up_at >= start, Lead.next_follow_up_at < start + crm.timedelta(days=1))
    elif follow_up == "upcoming":
        query = query.where(Lead.next_follow_up_at >= n)
    elif follow_up == "none":
        query = query.where(Lead.next_follow_up_at.is_(None))
    total = ctx.db.scalar(select(func.count()).select_from(query.subquery()))
    leads = list(ctx.db.scalars(query.order_by(SORTS[sort]).limit(limit).offset(offset)))
    contact_ids = [l.contact_id for l in leads if l.contact_id]
    contacts = {c.id: c for c in ctx.db.scalars(select(Contact).where(Contact.id.in_(contact_ids)))} if contact_ids else {}
    name_map = crm.names(ctx)
    return {"items": [crm.serialize_lead(ctx, l, name_map, contacts) for l in leads], "total": total}


@router.post("/import", response_model=ImportResult)
async def import_csv(file: UploadFile = File(...), ctx: Ctx = Depends(get_ctx)):
    """CSV columns (header row, case-insensitive): title, contact_name, business_name, email, phone,
    source, industry, requirement, budget_range, priority, estimated_value."""
    raw = await file.read(2_000_001)
    if len(raw) > 2_000_000:
        raise HTTPException(413, "CSV too large (2 MB max)")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(400, "CSV must be UTF-8")
    reader = csv.DictReader(io.StringIO(text))
    created, dupes, errors = 0, 0, []
    for i, row in enumerate(reader, start=2):
        if i > 5001:
            errors.append("Stopped after 5000 rows")
            break
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        try:
            title = row.get("title") or (f"Enquiry from {row.get('contact_name') or row.get('business_name')}" if (row.get("contact_name") or row.get("business_name")) else "")
            if not title:
                raise ValueError("missing title/contact_name")
            if crm.find_duplicates(ctx, row.get("email") or None, row.get("phone") or None):
                dupes += 1
                continue
            value = None
            if row.get("estimated_value"):
                try:
                    value = Decimal(row["estimated_value"].replace(",", ""))
                except InvalidOperation:
                    raise ValueError("estimated_value is not a number")
            body = LeadIn(
                title=title, contact_name=row.get("contact_name") or None, business_name=row.get("business_name") or None,
                email=row.get("email") or None, phone=row.get("phone") or None, source=row.get("source") or "CSV import",
                industry=row.get("industry") or None, requirement=row.get("requirement") or None,
                budget_range=row.get("budget_range") or None, priority=(row.get("priority") or "medium").lower(),
                estimated_value=value,
            )
            with ctx.db.begin_nested():
                create_lead(ctx, body)
            created += 1
        except Exception as e:  # validation errors are reported per row
            errors.append(f"Row {i}: {str(e).splitlines()[0][:200]}")
    ctx.db.commit()
    return ImportResult(created=created, skipped_duplicates=dupes, errors=errors[:50])


@router.get("/{lead_id}", response_model=LeadOut)
def get(lead_id: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    return crm.serialize_lead(ctx, crm.get_lead(ctx, lead_id), with_dupes=True)


def apply_lead_patch(ctx: Ctx, lead: Lead, body: LeadPatch, actor_type: str = "user") -> Lead:
    data = body.model_dump(exclude_unset=True)
    if "assigned_to" in data:
        crm.check_assignee(ctx, data["assigned_to"])
    before = audit.snapshot(lead)
    contact = _upsert_contact(ctx, lead, data.pop("contact_name", None), data.pop("business_name", None), data.pop("email", None), data.pop("phone", None))
    if contact:
        lead.contact_id = contact.id
    for k, v in data.items():
        setattr(lead, k, v)
    if data.get("status") and data["status"] != before["status"] and data["status"] != "new":
        lead.last_contacted_at = lead.last_contacted_at or crm.now()
    lead.score = crm.score_lead(lead, contact)
    lead.updated_at = crm.now()
    ctx.db.flush()
    audit.record(ctx.db, tenant_id=ctx.tenant_id, actor_id=ctx.user.id, actor_type=actor_type, action="lead.updated", entity_type="lead", entity_id=lead.id, before=before, after=audit.snapshot(lead))
    return lead


@router.patch("/{lead_id}", response_model=LeadOut)
def update(lead_id: uuid.UUID, body: LeadPatch, ctx: Ctx = Depends(get_ctx)):
    lead = apply_lead_patch(ctx, crm.get_lead(ctx, lead_id), body)
    ctx.db.commit()
    return crm.serialize_lead(ctx, lead, with_dupes=True)


@router.delete("/{lead_id}", status_code=204)
def archive(lead_id: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    lead = crm.get_lead(ctx, lead_id)
    if not ctx.sees_all and lead.created_by != ctx.user.id:
        raise HTTPException(403, "Only managers can archive leads they did not create")
    lead.deleted_at = crm.now()
    audit.record(ctx.db, tenant_id=ctx.tenant_id, actor_id=ctx.user.id, action="lead.archived", entity_type="lead", entity_id=lead.id)
    ctx.db.commit()


@router.get("/{lead_id}/activities", response_model=list[ActivityOut])
def lead_activities(lead_id: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    lead = crm.get_lead(ctx, lead_id)
    acts = ctx.db.scalars(select(Activity).where(Activity.tenant_id == ctx.tenant_id, Activity.lead_id == lead.id).order_by(Activity.created_at.desc()))
    nm = crm.names(ctx)
    return [{**ActivityOut.model_validate(a).model_dump(), "lead_title": lead.title, "assignee_name": nm.get(a.assigned_to)} for a in acts]


@router.get("/{lead_id}/history", response_model=list[AuditOut])
def lead_history(lead_id: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    lead = crm.get_lead(ctx, lead_id)
    return list(ctx.db.scalars(select(AuditLog).where(AuditLog.tenant_id == ctx.tenant_id, AuditLog.entity_id == lead.id).order_by(AuditLog.created_at.desc()).limit(100)))
