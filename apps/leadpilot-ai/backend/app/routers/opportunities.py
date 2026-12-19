import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from .. import audit
from ..deps import Ctx, get_ctx
from ..models import Lead, Opportunity
from ..schemas import OpportunityIn, OpportunityOut, OpportunityPatch, StageIn
from ..services import crm

router = APIRouter(prefix="/opportunities", tags=["opportunities"])


def _out(ctx: Ctx, o: Opportunity, nm=None, titles=None) -> dict:
    nm = nm if nm is not None else crm.names(ctx)
    d = OpportunityOut.model_validate(o).model_dump()
    d["owner_name"] = nm.get(o.owner_id)
    if o.lead_id:
        d["lead_title"] = titles.get(o.lead_id) if titles is not None else ctx.db.scalar(select(Lead.title).where(Lead.id == o.lead_id))
    return d


def _get(ctx: Ctx, oid: uuid.UUID) -> Opportunity:
    o = ctx.db.scalar(crm.opp_query(ctx).where(Opportunity.id == oid))
    if not o:
        raise HTTPException(404, "Opportunity not found")
    return o


@router.post("", response_model=OpportunityOut, status_code=201)
def create(body: OpportunityIn, ctx: Ctx = Depends(get_ctx)):
    crm.check_assignee(ctx, body.owner_id)
    if body.lead_id:
        crm.get_lead(ctx, body.lead_id)
    o = Opportunity(tenant_id=ctx.tenant_id, **body.model_dump(exclude={"owner_id"}), owner_id=body.owner_id or ctx.user.id)
    ctx.db.add(o)
    ctx.db.flush()
    audit.record(ctx.db, tenant_id=ctx.tenant_id, actor_id=ctx.user.id, action="opportunity.created", entity_type="opportunity", entity_id=o.id, after=audit.snapshot(o))
    ctx.db.commit()
    return _out(ctx, o)


@router.get("", response_model=list[OpportunityOut])
def list_opps(ctx: Ctx = Depends(get_ctx), stage: str | None = None, lead_id: uuid.UUID | None = None):
    q = crm.opp_query(ctx)
    if stage:
        q = q.where(Opportunity.stage == stage)
    if lead_id:
        q = q.where(Opportunity.lead_id == lead_id)
    opps = list(ctx.db.scalars(q.order_by(Opportunity.updated_at.desc()).limit(500)))
    lead_ids = [o.lead_id for o in opps if o.lead_id]
    titles = dict(ctx.db.execute(select(Lead.id, Lead.title).where(Lead.id.in_(lead_ids))).all()) if lead_ids else {}
    nm = crm.names(ctx)
    return [_out(ctx, o, nm, titles) for o in opps]


@router.patch("/{opp_id}", response_model=OpportunityOut)
def update(opp_id: uuid.UUID, body: OpportunityPatch, ctx: Ctx = Depends(get_ctx)):
    o = _get(ctx, opp_id)
    data = body.model_dump(exclude_unset=True)
    if "owner_id" in data:
        crm.check_assignee(ctx, data["owner_id"])
    before = audit.snapshot(o)
    for k, v in data.items():
        setattr(o, k, v)
    audit.record(ctx.db, tenant_id=ctx.tenant_id, actor_id=ctx.user.id, action="opportunity.updated", entity_type="opportunity", entity_id=o.id, before=before, after=audit.snapshot(o))
    ctx.db.commit()
    return _out(ctx, o)


@router.patch("/{opp_id}/stage", response_model=OpportunityOut)
def change_stage(opp_id: uuid.UUID, body: StageIn, ctx: Ctx = Depends(get_ctx)):
    o = _get(ctx, opp_id)
    if body.stage == "lost" and not (body.win_loss_reason or o.win_loss_reason):
        raise HTTPException(422, "A loss reason is required when marking an opportunity lost")
    before = {"stage": o.stage}
    o.stage = body.stage
    o.stage_changed_at = crm.now()
    if body.win_loss_reason:
        o.win_loss_reason = body.win_loss_reason
    if o.lead_id:  # keep the lead's status in step with its pipeline stage
        lead = ctx.db.scalar(select(Lead).where(Lead.id == o.lead_id, Lead.tenant_id == ctx.tenant_id))
        if lead:
            lead.status = body.stage
            if body.stage == "lost":
                lead.lost_reason = o.win_loss_reason
            lead.score = crm.score_lead(lead, None)
    audit.record(ctx.db, tenant_id=ctx.tenant_id, actor_id=ctx.user.id, action="opportunity.stage_changed", entity_type="opportunity", entity_id=o.id, before=before, after={"stage": o.stage, "reason": o.win_loss_reason})
    ctx.db.commit()
    return _out(ctx, o)
