import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, get_current_user
from ..models import Organization, Role, User, Workspace
from ..security import SYSTEM_ROLES, create_access_token, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterIn(BaseModel):
    organization_name: str = Field(min_length=2, max_length=200)
    full_name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


def user_out(u: User) -> dict:
    return {
        "id": u.id,
        "email": u.email,
        "full_name": u.full_name,
        "role": u.role.name,
        "permissions": u.role.permissions,
        "is_active": u.is_active,
        "last_login_at": u.last_login_at,
        "organization": {
            "id": u.organization.id,
            "name": u.organization.name,
            "slug": u.organization.slug,
            "fiscal_year_start_month": u.organization.fiscal_year_start_month,
            "currency": u.organization.currency,
            "timezone": u.organization.timezone,
        },
    }


def _slug(db: Session, name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60] or "org"
    slug, i = base, 1
    while db.scalar(select(Organization.id).where(Organization.slug == slug)):
        i += 1
        slug = f"{base}-{i}"
    return slug


def create_organization(db: Session, org_name: str, full_name: str, email: str, password: str) -> User:
    org = Organization(name=org_name, slug=_slug(db, org_name))
    db.add(org)
    db.flush()
    roles = {}
    for name, (desc, perms) in SYSTEM_ROLES.items():
        r = Role(org_id=org.id, name=name, description=desc, permissions=perms, is_system=True)
        db.add(r)
        roles[name] = r
    db.add(Workspace(org_id=org.id, name="Main workspace", is_default=True))
    db.flush()
    user = User(org_id=org.id, email=email.lower(), full_name=full_name, password_hash=hash_password(password), role_id=roles["Owner"].id)
    db.add(user)
    db.flush()
    return user


@router.post("/register", status_code=201)
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)):
    if db.scalar(select(User.id).where(User.email == body.email.lower())):
        raise HTTPException(409, "An account with this email already exists")
    user = create_organization(db, body.organization_name, body.full_name, body.email, body.password)
    audit(db, user, "org.created", "organization", user.org_id, {"name": body.organization_name}, request)
    db.commit()
    db.refresh(user)
    return {"access_token": create_access_token(user.id, user.org_id, user.token_version), "token_type": "bearer", "user": user_out(user)}


@router.post("/login")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Incorrect email or password")
    if not user.is_active:
        raise HTTPException(403, "This account is deactivated")
    user.last_login_at = datetime.now(timezone.utc)
    audit(db, user, "user.login", "user", user.id, {}, request)
    db.commit()
    return {"access_token": create_access_token(user.id, user.org_id, user.token_version), "token_type": "bearer", "user": user_out(user)}


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return user_out(user)


@router.post("/logout-all")
def logout_all(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Revoke every active session for this user."""
    u = db.get(User, user.id)
    u.token_version += 1
    db.commit()
    return {"ok": True}


class PasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


@router.post("/change-password")
def change_password(body: PasswordIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    u = db.get(User, user.id)
    if not verify_password(body.current_password, u.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    u.password_hash = hash_password(body.new_password)
    u.token_version += 1
    audit(db, u, "user.password_changed", "user", u.id)
    db.commit()
    db.refresh(u)
    return {"access_token": create_access_token(u.id, u.org_id, u.token_version), "token_type": "bearer"}
