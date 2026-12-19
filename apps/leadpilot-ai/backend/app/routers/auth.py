import logging
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import get_current_user
from ..models import Invitation, Membership, PasswordReset, RefreshToken, User
from ..schemas import (
    LoginIn,
    MeOut,
    PasswordResetConfirmIn,
    PasswordResetRequestIn,
    RefreshIn,
    RegisterIn,
    TokenOut,
)
from ..security import create_access_token, hash_password, hash_token, limiter, new_opaque_token, verify_password
from ..services.workspaces import create_workspace, workspaces_for

router = APIRouter(prefix="/auth", tags=["auth"])
log = logging.getLogger("leadpilot.auth")


def _now():
    return datetime.now(timezone.utc)


def _issue_tokens(db: Session, user: User, family_id: uuid.UUID | None = None) -> tuple[TokenOut, RefreshToken]:
    s = get_settings()
    raw = new_opaque_token()
    rt = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(raw),
        family_id=family_id or uuid.uuid4(),
        expires_at=_now() + timedelta(days=s.refresh_token_days),
    )
    db.add(rt)
    db.flush()
    out = TokenOut(access_token=create_access_token(user.id), refresh_token=raw, expires_in=s.access_token_minutes * 60)
    return out, rt


def _rate_limit(request: Request, bucket: str):
    ip = request.client.host if request.client else "unknown"
    if not limiter().hit(f"{bucket}:{ip}", get_settings().login_rate_limit_per_minute):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many attempts, try again in a minute")


@router.post("/register", response_model=TokenOut, status_code=201)
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)):
    _rate_limit(request, "register")
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "An account with this email already exists")
    user = User(full_name=body.full_name.strip(), email=email, password_hash=hash_password(body.password))
    db.add(user)
    db.flush()
    if body.invite_token:
        inv = db.scalar(select(Invitation).where(Invitation.token_hash == hash_token(body.invite_token)))
        if not inv or inv.status != "pending" or inv.expires_at < _now() or inv.email != email:
            raise HTTPException(400, "Invitation is invalid or expired")
        db.add(Membership(tenant_id=inv.tenant_id, user_id=user.id, role=inv.role))
        inv.status = "accepted"
    else:
        create_workspace(db, body.workspace_name or f"{body.full_name.split()[0]}'s workspace", user)
    out, _ = _issue_tokens(db, user)
    db.commit()
    return out


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    _rate_limit(request, "login")
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not user or user.status != "active" or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Incorrect email or password")
    out, _ = _issue_tokens(db, user)
    db.commit()
    return out


@router.post("/refresh", response_model=TokenOut)
def refresh(body: RefreshIn, db: Session = Depends(get_db)):
    rt = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(body.refresh_token)))
    if rt is None:
        raise HTTPException(401, "Invalid refresh token")
    if rt.revoked_at is not None:
        # Reuse of a rotated token: assume theft and revoke the whole session family.
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == rt.family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=_now())
        )
        db.commit()
        log.warning("refresh token reuse detected for user %s", rt.user_id)
        raise HTTPException(401, "Session revoked")
    if rt.expires_at < _now():
        raise HTTPException(401, "Refresh token expired")
    user = db.get(User, rt.user_id)
    if not user or user.status != "active":
        raise HTTPException(401, "User not active")
    out, new_rt = _issue_tokens(db, user, family_id=rt.family_id)
    rt.revoked_at = _now()
    rt.replaced_by = new_rt.id
    db.commit()
    return out


@router.post("/logout", status_code=204)
def logout(body: RefreshIn, db: Session = Depends(get_db)):
    rt = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(body.refresh_token)))
    if rt:
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == rt.family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=_now())
        )
        db.commit()


@router.post("/logout-all", status_code=204)
def logout_all(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.execute(update(RefreshToken).where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None)).values(revoked_at=_now()))
    db.commit()


@router.get("/me", response_model=MeOut)
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"user": user, "workspaces": workspaces_for(db, user)}


@router.post("/password-reset/request", status_code=202)
def password_reset_request(body: PasswordResetRequestIn, request: Request, db: Session = Depends(get_db)):
    _rate_limit(request, "pwreset")
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    resp = {"detail": "If that email exists, a reset link has been sent."}
    if user:
        raw = new_opaque_token()
        db.add(PasswordReset(user_id=user.id, token_hash=hash_token(raw), expires_at=_now() + timedelta(hours=1)))
        db.commit()
        # No email provider is wired up in the MVP. In development the token is returned
        # and logged so the flow can be exercised; never do this in production.
        if get_settings().environment != "production":
            log.info("password reset token for %s: %s", user.email, raw)
            resp["dev_reset_token"] = raw
    return resp


@router.post("/password-reset/confirm", status_code=204)
def password_reset_confirm(body: PasswordResetConfirmIn, db: Session = Depends(get_db)):
    pr = db.scalar(select(PasswordReset).where(PasswordReset.token_hash == hash_token(body.token)))
    if not pr or pr.used_at or pr.expires_at < _now():
        raise HTTPException(400, "Reset token is invalid or expired")
    user = db.get(User, pr.user_id)
    user.password_hash = hash_password(body.new_password)
    pr.used_at = _now()
    db.execute(update(RefreshToken).where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None)).values(revoked_at=_now()))
    db.commit()
