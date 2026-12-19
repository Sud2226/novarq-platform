import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select

from .. import audit
from ..deps import Ctx, get_ctx
from ..models import Activity, Lead
from ..schemas import ActivityIn, ActivityOut, ActivityPatch
from ..services import crm

router = APIRouter(prefix="/activities", tags=["activities"])


def out(ctx: Ctx, a: Activity, nm=None, titles=None) -> dict:
    nm = nm if nm is not None else crm.names(ctx)
    d = ActivityOut.model_validate(a).model_dump()
    d["assignee_name"] = nm.get(a.assigned_to)
    if a.lead_id:
        d["lead_title"] = titles.get(a.lead_id) if titles is not None else ctx.db.scalar(select(Lead.title).where(Lead.id == a.lead_id))
    return d


def create_activity(ctx: Ctx, body: ActivityIn, actor_type: str = "user") -> Activity:
    crm.check_assignee(ctx, body.assigned_to)
    lead = crm.get_lead(ctx, body.lead_id) if body.lead_id else None
    a = Activity(
        tenant_id=ctx.tenant_id, lead_id=body.lead_id, activity_type=body.activity_type, description=body.description,
        due_at=body.due_at, assigned_to=body.assigned_to or ctx.user.id, created_by=ctx.user.id,
        completed_at=crm.now() if body.completed else None,
    )
    ctx.db.add(a)
    if lead and body.activity_type in ("call", "meeting", "email", "whatsapp") and body.completed:
        lead.last_contacted_at = crm.now()
        if lead.status == "new":
            lead.status = "contacted"
    if lead and body.due_at and (lead.next_follow_up_at is None or body.due_at < lead.next_follow_up_at or lead.next_follow_up_at < crm.now()):
        lead.next_follow_up_at = body.due_at
    ctx.db.flush()
    audit.record(ctx.db, tenant_id=ctx.tenant_id, actor_id=ctx.user.id, actor_type=actor_type, action="activity.created", entity_type="activity", entity_id=a.id, after=audit.snapshot(a))
    return a


def _get(ctx: Ctx, aid: uuid.UUID) -> Activity:
    a = ctx.db.scalar(crm.activity_query(ctx).where(Activity.id == aid))
    if not a:
        raise HTTPException(404, "Activity not found")
    return a


@router.post("", response_model=ActivityOut, status_code=201)
def create(body: ActivityIn, ctx: Ctx = Depends(get_ctx)):
    a = create_activity(ctx, body)
    ctx.db.commit()
    return out(ctx, a)


@router.get("", response_model=list[ActivityOut])
def list_activities(
    ctx: Ctx = Depends(get_ctx),
    view: str = Query(default="all", pattern="^(all|today|overdue|upcoming|completed|open)$"),
    lead_id: uuid.UUID | None = None,
    mine: bool = False,
    limit: int = Query(default=100, ge=1, le=500),
):
    q = crm.activity_query(ctx)
    n = crm.now()
    start = n.replace(hour=0, minute=0, second=0, microsecond=0)
    if view == "today":
        q = q.where(Activity.completed_at.is_(None), Activity.due_at < start + crm.timedelta(days=1))
    elif view == "overdue":
        q = q.where(Activity.completed_at.is_(None), Activity.due_at < n)
    elif view == "upcoming":
        q = q.where(Activity.completed_at.is_(None), Activity.due_at >= n)
    elif view == "completed":
        q = q.where(Activity.completed_at.is_not(None))
    elif view == "open":
        q = q.where(Activity.completed_at.is_(None))
    if lead_id:
        q = q.where(Activity.lead_id == lead_id)
    if mine:
        q = q.where(Activity.assigned_to == ctx.user.id)
    order = Activity.due_at.asc().nulls_last() if view in ("today", "overdue", "upcoming", "open") else Activity.created_at.desc()
    acts = list(ctx.db.scalars(q.order_by(order).limit(limit)))
    lead_ids = [a.lead_id for a in acts if a.lead_id]
    titles = dict(ctx.db.execute(select(Lead.id, Lead.title).where(Lead.id.in_(lead_ids))).all()) if lead_ids else {}
    nm = crm.names(ctx)
    return [out(ctx, a, nm, titles) for a in acts]


@router.patch("/{activity_id}", response_model=ActivityOut)
def update(activity_id: uuid.UUID, body: ActivityPatch, ctx: Ctx = Depends(get_ctx)):
    a = _get(ctx, activity_id)
    data = body.model_dump(exclude_unset=True)
    if "assigned_to" in data:
        crm.check_assignee(ctx, data["assigned_to"])
    before = audit.snapshot(a)
    for k, v in data.items():
        setattr(a, k, v)
    audit.record(ctx.db, tenant_id=ctx.tenant_id, actor_id=ctx.user.id, action="activity.updated", entity_type="activity", entity_id=a.id, before=before, after=audit.snapshot(a))
    ctx.db.commit()
    return out(ctx, a)


@router.post("/{activity_id}/complete", response_model=ActivityOut)
def complete(activity_id: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    a = _get(ctx, activity_id)
    if a.completed_at is None:
        a.completed_at = crm.now()
        if a.lead_id and a.activity_type in ("call", "meeting", "email", "whatsapp"):
            lead = ctx.db.get(Lead, a.lead_id)
            lead.last_contacted_at = a.completed_at
            if lead.status == "new":
                lead.status = "contacted"
        audit.record(ctx.db, tenant_id=ctx.tenant_id, actor_id=ctx.user.id, action="activity.completed", entity_type="activity", entity_id=a.id)
        ctx.db.commit()
    return out(ctx, a)
