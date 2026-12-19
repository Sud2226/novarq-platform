import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit
from ..config import get_settings
from ..db import get_db, set_tenant_context
from ..deps import ROLE_RANK, get_current_user
from ..models import Invitation, Membership, Tenant, User
from ..schemas import InviteIn, InviteOut, MemberOut, RoleChangeIn, WorkspaceIn, WorkspaceOut
from ..security import hash_token, new_opaque_token
from ..services.workspaces import create_workspace, workspaces_for

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


def _membership(db: Session, user: User, workspace_id: uuid.UUID, min_role: str = "rep") -> Membership:
    m = db.scalar(
        select(Membership).where(
            Membership.tenant_id == workspace_id, Membership.user_id == user.id, Membership.status == "active"
        )
    )
    if not m:
        raise HTTPException(403, "No access to this workspace")
    if ROLE_RANK[m.role] < ROLE_RANK[min_role]:
        raise HTTPException(403, f"Requires {min_role} role or higher")
    set_tenant_context(db, workspace_id)
    return m


def _member_out(m: Membership, u: User) -> MemberOut:
    return MemberOut(id=m.id, user_id=u.id, full_name=u.full_name, email=u.email, role=m.role, status=m.status)


@router.post("", response_model=WorkspaceOut, status_code=201)
def create(body: WorkspaceIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = create_workspace(db, body.name, user)
    db.commit()
    return WorkspaceOut(id=t.id, name=t.name, slug=t.slug, role="owner")


@router.get("", response_model=list[WorkspaceOut])
def list_workspaces(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return workspaces_for(db, user)


@router.get("/{workspace_id}", response_model=WorkspaceOut)
def get_workspace(workspace_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    m = _membership(db, user, workspace_id)
    t = db.get(Tenant, workspace_id)
    return WorkspaceOut(id=t.id, name=t.name, slug=t.slug, role=m.role)


@router.get("/{workspace_id}/members", response_model=list[MemberOut])
def list_members(workspace_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _membership(db, user, workspace_id)
    rows = db.execute(
        select(Membership, User).join(User, User.id == Membership.user_id).where(Membership.tenant_id == workspace_id).order_by(Membership.created_at)
    ).all()
    return [_member_out(m, u) for m, u in rows]


@router.post("/{workspace_id}/members", response_model=InviteOut, status_code=201)
def invite_member(workspace_id: uuid.UUID, body: InviteIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    me = _membership(db, user, workspace_id, "admin")
    if body.role == "admin" and me.role != "owner":
        raise HTTPException(403, "Only the owner can invite admins")
    email = body.email.lower()
    existing = db.scalar(select(User).where(User.email == email))
    if existing:
        if db.scalar(select(Membership).where(Membership.tenant_id == workspace_id, Membership.user_id == existing.id)):
            raise HTTPException(409, "Already a member")
        m = Membership(tenant_id=workspace_id, user_id=existing.id, role=body.role)
        db.add(m)
        db.flush()
        audit.record(db, tenant_id=workspace_id, actor_id=user.id, action="member.added", entity_type="membership", entity_id=m.id, after={"email": email, "role": body.role})
        db.commit()
        return InviteOut(status="added", member=_member_out(m, existing))
    raw = new_opaque_token()
    inv = Invitation(
        tenant_id=workspace_id, email=email, role=body.role, token_hash=hash_token(raw), invited_by=user.id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
    )
    db.add(inv)
    db.flush()
    audit.record(db, tenant_id=workspace_id, actor_id=user.id, action="member.invited", entity_type="invitation", entity_id=inv.id, after={"email": email, "role": body.role})
    db.commit()
    # No email provider in the MVP: hand the token back outside production so it can be shared manually.
    return InviteOut(status="invited", invite_token=raw if get_settings().environment != "production" else None)


@router.patch("/{workspace_id}/members/{member_id}", response_model=MemberOut)
def change_role(workspace_id: uuid.UUID, member_id: uuid.UUID, body: RoleChangeIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    me = _membership(db, user, workspace_id, "admin")
    m = db.scalar(select(Membership).where(Membership.id == member_id, Membership.tenant_id == workspace_id))
    if not m:
        raise HTTPException(404, "Member not found")
    if (body.role in ("owner", "admin") or m.role in ("owner", "admin")) and me.role != "owner":
        raise HTTPException(403, "Only the owner can grant or change owner/admin roles")
    if m.role == "owner" and body.role != "owner":
        owners = db.scalar(select(func.count()).select_from(Membership).where(Membership.tenant_id == workspace_id, Membership.role == "owner"))
        if owners <= 1:
            raise HTTPException(400, "A workspace needs at least one owner")
    before = m.role
    m.role = body.role
    audit.record(db, tenant_id=workspace_id, actor_id=user.id, action="member.role_changed", entity_type="membership", entity_id=m.id, before={"role": before}, after={"role": body.role})
    db.commit()
    return _member_out(m, db.get(User, m.user_id))
