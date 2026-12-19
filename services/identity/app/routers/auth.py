"""Sign-in, sign-out, the current session, and password changes."""
from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit, registry, sessions
from ..config import get_settings
from ..db import get_db
from ..deps import check_origin, client_ip, current_session
from ..models import User, utcnow
from ..ratelimit import login_limiter
from ..security import _ph, burn_time, hash_password, password_problems, verify_password
from ..sessions import SessionView, aware

router = APIRouter(prefix="/auth", tags=["auth"])
WRONG = "Wrong username or password"


class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class PasswordIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_password: str = Field(max_length=256)
    new_password: str = Field(max_length=256)


def session_payload(db: Session, view: SessionView) -> dict:
    # Only apps shown on the launcher (deployed on this server) are offered for switching.
    names = {a["slug"]: a["name"] for a in registry.all_apps(db) if a["visible"]}
    apps = sorted(names) if view.platform_role == "super_admin" else sorted(a for a in view.grants if a in names)
    return {
        "user": {
            "id": str(view.user_id), "username": view.username, "full_name": view.full_name,
            "email": view.email, "platform_role": view.platform_role,
        },
        "must_change_password": view.must_change_password,
        "csrf_token": view.csrf_token,
        "access": [{"app": a, "name": names.get(a, a), "level": view.level_for(a)} for a in apps if view.level_for(a)],
    }


def _set_cookie(response: Response, token: str) -> None:
    s = get_settings()
    response.set_cookie(
        s.cookie_name, token, max_age=s.session_absolute_hours * 3600, httponly=True,
        secure=s.cookie_secure, samesite="lax", path="/",
    )


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)) -> dict:
    s = get_settings()
    check_origin(request)
    ip = client_ip(request)
    if not login_limiter.allow(f"ip:{ip}", s.login_attempts_per_minute_per_ip):
        raise HTTPException(429, "Too many sign-in attempts. Wait a minute and try again.")

    username = body.username.strip().lower()
    user = db.scalar(select(User).where(func.lower(User.username) == username))
    now = utcnow()
    if user is None:
        burn_time(body.password)
        audit.record(db, "login.failure", ip=ip, detail={"username": username[:64], "reason": "unknown user"})
        db.commit()
        raise HTTPException(401, WRONG)
    if user.locked_until and aware(user.locked_until) > now:
        burn_time(body.password)
        minutes = max(1, int((aware(user.locked_until) - now).total_seconds() // 60) + 1)
        raise HTTPException(429, f"Too many failed attempts. Try again in {minutes} minute(s).")
    if not verify_password(body.password, user.password_hash) or user.status != "active":
        user.failed_logins += 1
        reason = "disabled" if user.status != "active" else "bad password"
        if user.failed_logins >= s.login_failures_before_lock:
            user.locked_until = now + timedelta(minutes=s.login_lock_minutes)
            user.failed_logins = 0
            audit.record(db, "login.locked", actor=user, target_type="user", target_id=user.id, ip=ip)
        audit.record(db, "login.failure", actor=user, target_type="user", target_id=user.id, ip=ip,
                     detail={"reason": reason})
        db.commit()
        raise HTTPException(401, WRONG)

    if _ph.check_needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
    user.failed_logins = 0
    user.locked_until = None
    user.last_login_at = now
    token, row = sessions.create(db, user, ip=ip, user_agent=request.headers.get("user-agent", ""))
    audit.record(db, "login.success", actor=user, target_type="user", target_id=user.id, ip=ip)
    db.commit()
    _set_cookie(response, token)
    view = sessions.load(db, token, use_cache=False)
    assert view is not None
    return session_payload(db, view)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, view: SessionView = Depends(current_session),
           db: Session = Depends(get_db)) -> Response:
    sessions.revoke(db, view.token_hash)
    audit.record(db, "logout", actor=_actor(view), target_type="user", target_id=view.user_id, ip=client_ip(request))
    db.commit()
    s = get_settings()
    response.delete_cookie(s.cookie_name, path="/", secure=s.cookie_secure, httponly=True, samesite="lax")
    response.status_code = 204
    return response


@router.get("/session")
def session_info(view: SessionView = Depends(current_session), db: Session = Depends(get_db)) -> dict:
    return session_payload(db, view)


@router.post("/password", status_code=204)
def change_password(body: PasswordIn, request: Request, view: SessionView = Depends(current_session),
                    db: Session = Depends(get_db)) -> Response:
    user = db.get(User, view.user_id)
    if user is None or not verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "Your current password is wrong")
    problems = password_problems(body.new_password, user.username)
    if body.new_password == body.current_password:
        problems.append("Choose a password you haven't used here before.")
    if problems:
        raise HTTPException(422, " ".join(problems))
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    sessions.revoke_all(db, user.id, except_hash=view.token_hash)
    audit.record(db, "password.change", actor=user, target_type="user", target_id=user.id, ip=client_ip(request))
    db.commit()
    sessions.clear_cache(user.id)
    return Response(status_code=204)


def _actor(view: SessionView):
    class A:
        id = view.user_id
        username = view.username
    return A
