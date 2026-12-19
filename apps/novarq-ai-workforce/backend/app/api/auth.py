import re
import secrets
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import Principal, get_principal
from app.core.security import create_access_token, hash_password, verify_password
from app.models import Organisation, User, Role, Department, SubscriptionPlan, ApprovalPolicy
from app.services.audit import audit

router = APIRouter(prefix="/auth", tags=["auth"])

DEFAULT_DEPARTMENTS = ["Accounts", "Sales", "Purchase", "HR", "Operations", "Customer Support"]
DEFAULT_POLICIES = [
    ("email.send", True, "approver", None, "Outgoing emails need approval"),
    ("db.post_invoice", True, "approver", None, "Posting invoices to the accounts ledger needs approval"),
    ("http.write", True, "approver", None, "API write calls (POST/PUT/PATCH/DELETE) need approval"),
    ("browser.submit", True, "approver", None, "Submitting forms in external applications needs approval"),
]


def _password_ok(p: str) -> str:
    if len(p) < 8 or not re.search(r"[A-Za-z]", p) or not re.search(r"\d", p):
        raise ValueError("Password must be at least 8 characters and include letters and numbers")
    return p


class RegisterIn(BaseModel):
    org_name: str = Field(min_length=2, max_length=200)
    org_type: str = Field("micro", pattern="^(micro|small|medium|enterprise)$")
    industry: str = Field("other", max_length=80)
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    password: str

    _pw = field_validator("password")(classmethod(lambda cls, v: _password_ok(v)))


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str
    _pw = field_validator("new_password")(classmethod(lambda cls, v: _password_ok(v)))


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:80] or "org"


def user_out(u: User) -> dict:
    return {"id": u.id, "email": u.email, "full_name": u.full_name, "role": u.role.key, "role_name": u.role.name,
            "department_id": u.department_id, "job_title": u.job_title, "is_active": u.is_active,
            "last_login_at": u.last_login_at, "created_at": u.created_at}


def org_out(o: Organisation) -> dict:
    return {"id": o.id, "name": o.name, "slug": o.slug, "org_type": o.org_type, "industry": o.industry,
            "gstin": o.gstin, "address": o.address, "country": o.country, "timezone": o.timezone,
            "settings": o.settings or {}, "onboarded": o.onboarded, "plan": o.plan.key if o.plan else None,
            "plan_name": o.plan.name if o.plan else None, "subscription_status": o.subscription_status,
            "created_at": o.created_at}


def create_organisation(db: Session, data: RegisterIn) -> tuple[Organisation, User]:
    if db.scalar(select(User).where(User.email == data.email.lower())):
        raise HTTPException(409, "An account with this email already exists")
    slug = slugify(data.org_name)
    if db.scalar(select(Organisation).where(Organisation.slug == slug)):
        slug = f"{slug}-{secrets.token_hex(3)}"
    plan = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.key == "starter"))
    org = Organisation(name=data.org_name, slug=slug, org_type=data.org_type, industry=data.industry,
                       plan_id=plan.id if plan else None,
                       settings={"retention_days": 365, "allowed_domains": [], "hourly_cost_inr": 400})
    db.add(org)
    db.flush()
    depts = {}
    for d in DEFAULT_DEPARTMENTS:
        dep = Department(org_id=org.id, name=d)
        db.add(dep)
        depts[d] = dep
    for action, req, role, thr, desc in DEFAULT_POLICIES:
        db.add(ApprovalPolicy(org_id=org.id, action=action, requires_approval=req, approver_role=role,
                              amount_threshold=thr, description=desc))
    admin_role = db.scalar(select(Role).where(Role.key == "org_admin", Role.org_id.is_(None)))
    if admin_role is None:
        raise HTTPException(500, "Roles not seeded. Run `python -m app.seed`.")
    db.flush()
    user = User(org_id=org.id, email=data.email.lower(), full_name=data.full_name,
                password_hash=hash_password(data.password), role_id=admin_role.id)
    db.add(user)
    db.flush()
    return org, user


@router.post("/register", status_code=201)
def register(data: RegisterIn, request: Request, db: Session = Depends(get_db)):
    org, user = create_organisation(db, data)
    audit(db, org.id, "org.registered", user_id=user.id, actor_name=user.full_name, entity_type="organisation",
          entity_id=org.id, ip=request.client.host if request.client else None)
    db.commit()
    db.refresh(user)
    return {"access_token": create_access_token(user.id, org.id, user.token_version), "token_type": "bearer",
            "user": user_out(user), "organisation": org_out(org)}


@router.post("/login")
def login(data: LoginIn, request: Request, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email.lower(), User.deleted_at.is_(None)))
    ip = request.client.host if request.client else None
    if not user or not verify_password(data.password, user.password_hash):
        if user:
            audit(db, user.org_id, "auth.login_failed", user_id=user.id, ip=ip, commit=True)
        raise HTTPException(401, "Invalid email or password")
    if not user.is_active:
        raise HTTPException(403, "Account is deactivated")
    user.last_login_at = datetime.now(timezone.utc)
    audit(db, user.org_id, "auth.login", user_id=user.id, actor_name=user.full_name, ip=ip)
    db.commit()
    org = db.get(Organisation, user.org_id)
    return {"access_token": create_access_token(user.id, user.org_id, user.token_version), "token_type": "bearer",
            "user": user_out(user), "organisation": org_out(org)}


@router.get("/me")
def me(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    if not p.user:
        raise HTTPException(400, "API keys have no user profile")
    org = db.get(Organisation, p.org_id)
    return {"user": user_out(p.user), "organisation": org_out(org), "permissions": sorted(p.permissions)}


@router.post("/logout")
def logout(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    """Revokes all existing tokens of the user (token versioning)."""
    if p.user:
        u = db.get(User, p.user.id)
        u.token_version += 1
        audit(db, p.org_id, "auth.logout", user_id=u.id, actor_name=u.full_name)
        db.commit()
    return {"ok": True}


@router.post("/change-password")
def change_password(data: ChangePasswordIn, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    u = db.get(User, p.user.id)
    if not verify_password(data.current_password, u.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    u.password_hash = hash_password(data.new_password)
    u.token_version += 1
    audit(db, p.org_id, "auth.password_changed", user_id=u.id, actor_name=u.full_name)
    db.commit()
    return {"access_token": create_access_token(u.id, u.org_id, u.token_version)}
