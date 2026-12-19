from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, get_current_user, require
from ..models import AuditLog, Organization, Role, User
from ..security import hash_password
from .auth import user_out

router = APIRouter(prefix="/api/org", tags=["organisation"])


class OrgPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    fiscal_year_start_month: int | None = Field(default=None, ge=1, le=12)
    currency: str | None = Field(default=None, max_length=8)
    timezone: str | None = None
    data_region: str | None = None
    retention_days: int | None = Field(default=None, ge=1)


def org_out(o: Organization) -> dict:
    return {
        "id": o.id, "name": o.name, "slug": o.slug, "fiscal_year_start_month": o.fiscal_year_start_month,
        "currency": o.currency, "timezone": o.timezone, "data_region": o.data_region,
        "retention_days": o.retention_days, "created_at": o.created_at,
    }


@router.get("")
def get_org(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return org_out(db.get(Organization, user.org_id))


@router.patch("")
def patch_org(body: OrgPatch, request: Request, user: User = Depends(require("org.manage")), db: Session = Depends(get_db)):
    org = db.get(Organization, user.org_id)
    changes = body.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(org, k, v)
    audit(db, user, "org.updated", "organization", org.id, changes, request)
    db.commit()
    return org_out(org)


@router.get("/roles")
def roles(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rs = db.scalars(select(Role).where(Role.org_id == user.org_id).order_by(Role.created_at)).all()
    return [{"id": r.id, "name": r.name, "description": r.description, "permissions": r.permissions, "is_system": r.is_system} for r in rs]


@router.get("/users")
def users(user: User = Depends(require("users.view")), db: Session = Depends(get_db)):
    us = db.scalars(select(User).where(User.org_id == user.org_id).order_by(User.created_at)).all()
    return [user_out(u) for u in us]


class UserIn(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1)
    role_id: str
    password: str = Field(min_length=8, max_length=128)


class UserPatch(BaseModel):
    full_name: str | None = None
    role_id: str | None = None
    is_active: bool | None = None


def _role(db: Session, org_id: str, role_id: str) -> Role:
    r = db.get(Role, role_id)
    if not r or r.org_id != org_id:
        raise HTTPException(400, "Unknown role")
    return r


@router.post("/users", status_code=201)
def add_user(body: UserIn, request: Request, user: User = Depends(require("org.manage")), db: Session = Depends(get_db)):
    if db.scalar(select(User.id).where(User.email == body.email.lower())):
        raise HTTPException(409, "A user with this email already exists")
    role = _role(db, user.org_id, body.role_id)
    if role.name == "Owner" and user.role.name != "Owner":
        raise HTTPException(403, "Only an owner can add another owner")
    u = User(org_id=user.org_id, email=body.email.lower(), full_name=body.full_name, role_id=role.id, password_hash=hash_password(body.password))
    db.add(u)
    db.flush()
    audit(db, user, "user.created", "user", u.id, {"email": u.email, "role": role.name}, request)
    db.commit()
    db.refresh(u)
    return user_out(u)


@router.patch("/users/{user_id}")
def patch_user(user_id: str, body: UserPatch, request: Request, user: User = Depends(require("org.manage")), db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u or u.org_id != user.org_id:
        raise HTTPException(404, "User not found")
    changes = body.model_dump(exclude_unset=True)
    if "role_id" in changes:
        new_role = _role(db, user.org_id, changes["role_id"])
        if (new_role.name == "Owner" or u.role.name == "Owner") and user.role.name != "Owner":
            raise HTTPException(403, "Only an owner can change owner roles")
        if u.role.name == "Owner" and new_role.name != "Owner" and _owner_count(db, user.org_id) <= 1:
            raise HTTPException(400, "The organisation needs at least one owner")
        u.role_id = new_role.id
    if "is_active" in changes:
        if u.id == user.id and not changes["is_active"]:
            raise HTTPException(400, "You cannot deactivate yourself")
        u.is_active = changes["is_active"]
        u.token_version += 1
    if "full_name" in changes:
        u.full_name = changes["full_name"]
    audit(db, user, "user.updated", "user", u.id, changes, request)
    db.commit()
    db.refresh(u)
    return user_out(u)


def _owner_count(db: Session, org_id: str) -> int:
    return db.scalar(select(func.count(User.id)).join(Role, Role.id == User.role_id).where(User.org_id == org_id, Role.name == "Owner", User.is_active.is_(True)))


@router.get("/audit")
def audit_log(
    user: User = Depends(require("audit.view")),
    db: Session = Depends(get_db),
    limit: int = Query(100, le=500),
    entity_type: str | None = None,
):
    stmt = select(AuditLog, User.email).outerjoin(User, User.id == AuditLog.user_id).where(AuditLog.org_id == user.org_id)
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    rows = db.execute(stmt.order_by(AuditLog.created_at.desc()).limit(limit)).all()
    return [
        {"id": a.id, "action": a.action, "entity_type": a.entity_type, "entity_id": a.entity_id, "details": a.details,
         "user_email": email, "ip_address": a.ip_address, "created_at": a.created_at}
        for a, email in rows
    ]
