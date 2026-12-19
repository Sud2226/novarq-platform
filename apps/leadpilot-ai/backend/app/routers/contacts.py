import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select

from .. import audit
from ..deps import Ctx, get_ctx
from ..models import Contact
from ..schemas import ContactIn, ContactOut, ContactPatch

router = APIRouter(prefix="/contacts", tags=["contacts"])


def _get(ctx: Ctx, cid: uuid.UUID) -> Contact:
    c = ctx.db.scalar(select(Contact).where(Contact.id == cid, Contact.tenant_id == ctx.tenant_id, Contact.deleted_at.is_(None)))
    if not c:
        raise HTTPException(404, "Contact not found")
    return c


@router.get("", response_model=list[ContactOut])
def list_contacts(ctx: Ctx = Depends(get_ctx), q: str | None = Query(default=None, max_length=200), limit: int = Query(100, ge=1, le=500)):
    query = select(Contact).where(Contact.tenant_id == ctx.tenant_id, Contact.deleted_at.is_(None))
    if q:
        like = f"%{q.lower()}%"
        query = query.where(or_(func.lower(Contact.name).like(like), func.lower(Contact.company).like(like), func.lower(Contact.email).like(like), Contact.phone.like(like)))
    return list(ctx.db.scalars(query.order_by(Contact.created_at.desc()).limit(limit)))


@router.post("", response_model=ContactOut, status_code=201)
def create(body: ContactIn, ctx: Ctx = Depends(get_ctx)):
    c = Contact(tenant_id=ctx.tenant_id, **body.model_dump())
    if c.email:
        c.email = c.email.lower()
    ctx.db.add(c)
    ctx.db.flush()
    audit.record(ctx.db, tenant_id=ctx.tenant_id, actor_id=ctx.user.id, action="contact.created", entity_type="contact", entity_id=c.id, after=audit.snapshot(c))
    ctx.db.commit()
    return c


@router.get("/{contact_id}", response_model=ContactOut)
def get(contact_id: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    return _get(ctx, contact_id)


@router.patch("/{contact_id}", response_model=ContactOut)
def update(contact_id: uuid.UUID, body: ContactPatch, ctx: Ctx = Depends(get_ctx)):
    c = _get(ctx, contact_id)
    before = audit.snapshot(c)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(c, k, v.lower() if k == "email" and v else v)
    audit.record(ctx.db, tenant_id=ctx.tenant_id, actor_id=ctx.user.id, action="contact.updated", entity_type="contact", entity_id=c.id, before=before, after=audit.snapshot(c))
    ctx.db.commit()
    return c


@router.delete("/{contact_id}", status_code=204)
def archive(contact_id: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    if not ctx.sees_all:
        raise HTTPException(403, "Requires manager role or higher")
    c = _get(ctx, contact_id)
    from ..services.crm import now
    c.deleted_at = now()
    audit.record(ctx.db, tenant_id=ctx.tenant_id, actor_id=ctx.user.id, action="contact.archived", entity_type="contact", entity_id=c.id)
    ctx.db.commit()
