import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select

from ..deps import Ctx, get_ctx, require_role
from ..models import AuditLog, Draft, Lead
from ..schemas import AuditOut, DraftOut
from ..services import crm

router = APIRouter(tags=["audit", "drafts"])


@router.get("/audit-logs", response_model=list[AuditOut])
def audit_logs(
    ctx: Ctx = Depends(require_role("manager")),
    actor_type: str | None = Query(default=None, pattern="^(user|ai|system)$"),
    entity_type: str | None = None,
    limit: int = Query(100, ge=1, le=500),
):
    q = select(AuditLog).where(AuditLog.tenant_id == ctx.tenant_id)
    if actor_type:
        q = q.where(AuditLog.actor_type == actor_type)
    if entity_type:
        q = q.where(AuditLog.entity_type == entity_type)
    return list(ctx.db.scalars(q.order_by(AuditLog.created_at.desc()).limit(limit)))


@router.get("/drafts", response_model=list[DraftOut])
def drafts(ctx: Ctx = Depends(get_ctx), lead_id: uuid.UUID | None = None):
    q = select(Draft).where(Draft.tenant_id == ctx.tenant_id)
    if lead_id:
        crm.get_lead(ctx, lead_id)
        q = q.where(Draft.lead_id == lead_id)
    elif not ctx.sees_all:
        q = q.where(Draft.created_by == ctx.user.id)
    return list(ctx.db.scalars(q.order_by(Draft.created_at.desc()).limit(100)))


@router.get("/drafts/{draft_id}", response_model=DraftOut)
def draft(draft_id: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    d = ctx.db.scalar(select(Draft).where(Draft.id == draft_id, Draft.tenant_id == ctx.tenant_id))
    if not d or (not ctx.sees_all and d.created_by != ctx.user.id):
        raise HTTPException(404, "Draft not found")
    return d
