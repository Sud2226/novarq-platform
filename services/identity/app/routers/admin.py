"""Administration: users, platform roles, per-app access, the app registry, audit log and system health."""
from __future__ import annotations

import asyncio
import time
import uuid

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import audit, registry, sessions
from ..config import get_settings
from ..db import get_db
from ..deps import admin_session, client_ip
from ..models import (ACCESS_LEVELS, APP_STATUSES, PLATFORM_ROLES, AppAccess, AppGrant, Application, AuditLog,
                      Notification, User, utcnow)
from ..security import generate_password, hash_password
from ..sessions import SessionView

router = APIRouter(prefix="/auth/admin", tags=["admin"])
USERNAME_RE = r"^[a-z0-9][a-z0-9._-]{1,63}$"


def _check_levels(v: dict[str, str | None]) -> dict[str, str | None]:
    for app, level in v.items():
        if level is not None and level not in ACCESS_LEVELS:
            raise ValueError(f"{app}: level must be one of {ACCESS_LEVELS} or null")
    return v


class GrantsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    grants: dict[str, str | None]

    @field_validator("grants")
    @classmethod
    def valid_levels(cls, v: dict[str, str | None]) -> dict[str, str | None]:
        return _check_levels(v)


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(pattern=USERNAME_RE)
    full_name: str = Field(default="", max_length=200)
    email: EmailStr | None = None
    platform_role: str = "standard"
    grants: dict[str, str | None] = {}

    @field_validator("grants")
    @classmethod
    def valid_levels(cls, v: dict[str, str | None]) -> dict[str, str | None]:
        return _check_levels(v)


class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    full_name: str | None = Field(default=None, max_length=200)
    email: EmailStr | None = None
    platform_role: str | None = None
    status: str | None = Field(default=None, pattern="^(active|disabled)$")


class AppUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=2000)
    logo_url: str | None = Field(default=None, max_length=300)
    status: str | None = None
    visible: bool | None = None
    maintenance: bool | None = None
    maintenance_message: str | None = Field(default=None, max_length=500)
    sort_order: int | None = None
    features: dict | None = None
    health_url: str | None = Field(default=None, max_length=300)


class NotificationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(default="", max_length=4000)
    user_id: uuid.UUID | None = None
    app_slug: str | None = None


def _actor(view: SessionView):
    class A:
        id = view.user_id
        username = view.username
    return A


def _user_out(db: Session, u: User) -> dict:
    grants = {g.app_slug: g.level for g in db.scalars(select(AppGrant).where(AppGrant.user_id == u.id))}
    return {
        "id": str(u.id), "username": u.username, "full_name": u.full_name, "email": u.email,
        "platform_role": u.platform_role, "status": u.status, "must_change_password": u.must_change_password,
        "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
        "created_at": u.created_at.isoformat(), "grants": grants,
    }


def _guard_role_change(view: SessionView, target: User | None, new_role: str | None) -> None:
    if new_role is not None and new_role not in PLATFORM_ROLES:
        raise HTTPException(422, f"platform_role must be one of {PLATFORM_ROLES}")
    touches_super = new_role == "super_admin" or (target is not None and target.platform_role == "super_admin")
    if touches_super and view.platform_role != "super_admin":
        raise HTTPException(403, "Only a Super Administrator can create or change a Super Administrator")


def _check_apps(db: Session, grants: dict[str, str | None]) -> None:
    unknown = set(grants) - {a["slug"] for a in registry.all_apps(db)}
    if unknown:
        raise HTTPException(422, f"Unknown application(s): {', '.join(sorted(unknown))}")


def _apply_grants(db: Session, view: SessionView, user: User, grants: dict[str, str | None]) -> dict:
    _check_apps(db, grants)
    before = {g.app_slug: g.level for g in db.scalars(select(AppGrant).where(AppGrant.user_id == user.id))}
    for app, level in grants.items():
        db.execute(delete(AppGrant).where(AppGrant.user_id == user.id, AppGrant.app_slug == app))
        if level is not None:
            db.add(AppGrant(user_id=user.id, app_slug=app, level=level, granted_by=view.user_id))
    after = {**{k: v for k, v in before.items() if k not in grants}, **{k: v for k, v in grants.items() if v}}
    return {"before": before, "after": after}


def _active_super_admins(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(User)
                     .where(User.platform_role == "super_admin", User.status == "active")) or 0


# ---------------------------------------------------------------- users


@router.get("/users")
def list_users(view: SessionView = Depends(admin_session), db: Session = Depends(get_db)) -> list[dict]:
    return [_user_out(db, u) for u in db.scalars(select(User).order_by(User.username))]


@router.post("/users", status_code=201)
def create_user(body: UserCreate, request: Request, view: SessionView = Depends(admin_session),
                db: Session = Depends(get_db)) -> dict:
    _guard_role_change(view, None, body.platform_role)
    _check_apps(db, body.grants)
    temp = generate_password()
    user = User(username=body.username.lower(), full_name=body.full_name,
                email=body.email.lower() if body.email else None, platform_role=body.platform_role,
                password_hash=hash_password(temp), must_change_password=True)
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "That username or email is already in use")
    change = _apply_grants(db, view, user, body.grants)
    audit.record(db, "user.create", actor=_actor(view), target_type="user", target_id=user.id, ip=client_ip(request),
                 detail={"username": user.username, "platform_role": user.platform_role, "grants": change["after"]})
    db.commit()
    return {**_user_out(db, user), "temporary_password": temp}


@router.patch("/users/{user_id}")
def update_user(user_id: uuid.UUID, body: UserUpdate, request: Request, view: SessionView = Depends(admin_session),
                db: Session = Depends(get_db)) -> dict:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "No such user")
    _guard_role_change(view, user, body.platform_role)
    changes = body.model_dump(exclude_unset=True)
    demoting = "platform_role" in changes and user.platform_role == "super_admin" and changes["platform_role"] != "super_admin"
    disabling = changes.get("status") == "disabled" and user.platform_role == "super_admin"
    if (demoting or disabling) and _active_super_admins(db) <= 1:
        raise HTTPException(409, "This is the last active Super Administrator")
    if user.id == view.user_id and changes.get("status") == "disabled":
        raise HTTPException(409, "You can't disable your own account")
    if "email" in changes and changes["email"]:
        changes["email"] = changes["email"].lower()
    for k, v in changes.items():
        setattr(user, k, v)
    if changes.get("status") == "disabled":
        sessions.revoke_all(db, user.id)
    audit.record(db, "user.update", actor=_actor(view), target_type="user", target_id=user.id, ip=client_ip(request),
                 detail={k: (v if k != "email" else "changed") for k, v in changes.items()})
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "That email is already used by another account")
    sessions.clear_cache(user.id)
    return _user_out(db, user)


@router.put("/users/{user_id}/grants")
def set_grants(user_id: uuid.UUID, body: GrantsIn, request: Request, view: SessionView = Depends(admin_session),
               db: Session = Depends(get_db)) -> dict:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "No such user")
    _guard_role_change(view, user, None)
    change = _apply_grants(db, view, user, body.grants)
    audit.record(db, "grants.update", actor=_actor(view), target_type="user", target_id=user.id,
                 ip=client_ip(request), detail=change)
    db.commit()
    sessions.clear_cache(user.id)
    return _user_out(db, user)


@router.post("/users/{user_id}/reset-password")
def reset_password(user_id: uuid.UUID, request: Request, view: SessionView = Depends(admin_session),
                   db: Session = Depends(get_db)) -> dict:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "No such user")
    _guard_role_change(view, user, None)
    temp = generate_password()
    user.password_hash = hash_password(temp)
    user.must_change_password = True
    user.failed_logins = 0
    user.locked_until = None
    sessions.revoke_all(db, user.id)
    audit.record(db, "user.password_reset", actor=_actor(view), target_type="user", target_id=user.id,
                 ip=client_ip(request))
    db.commit()
    return {"temporary_password": temp}


@router.post("/users/{user_id}/revoke-sessions")
def revoke_sessions(user_id: uuid.UUID, request: Request, view: SessionView = Depends(admin_session),
                    db: Session = Depends(get_db)) -> dict:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "No such user")
    n = sessions.revoke_all(db, user.id)
    audit.record(db, "user.sessions_revoked", actor=_actor(view), target_type="user", target_id=user.id,
                 ip=client_ip(request), detail={"count": n})
    db.commit()
    return {"revoked": n}


# ---------------------------------------------------------------- applications


@router.get("/apps")
def list_apps(view: SessionView = Depends(admin_session), db: Session = Depends(get_db)) -> list[dict]:
    users = dict(db.execute(select(AppGrant.app_slug, func.count()).group_by(AppGrant.app_slug)).all())
    return [{
        "slug": a.slug, "name": a.name, "description": a.description, "path_prefix": a.path_prefix,
        "logo_url": a.logo_url, "health_url": a.health_url, "status": a.status, "visible": a.visible,
        "maintenance": a.maintenance, "maintenance_message": a.maintenance_message, "sort_order": a.sort_order,
        "features": a.features or {}, "users_granted": users.get(a.slug, 0),
    } for a in db.scalars(select(Application).order_by(Application.sort_order))]


@router.patch("/apps/{slug}")
def update_app(slug: str, body: AppUpdate, request: Request, view: SessionView = Depends(admin_session),
               db: Session = Depends(get_db)) -> dict:
    app = db.get(Application, slug)
    if app is None:
        raise HTTPException(404, "No such application")
    changes = body.model_dump(exclude_unset=True)
    if "status" in changes and changes["status"] not in APP_STATUSES:
        raise HTTPException(422, f"status must be one of {APP_STATUSES}")
    if "health_url" in changes and view.platform_role != "super_admin":
        raise HTTPException(403, "Only a Super Administrator can change where health checks go")
    for k, v in changes.items():
        setattr(app, k, v)
    audit.record(db, "app.update", actor=_actor(view), target_type="app", target_id=slug, ip=client_ip(request),
                 detail=changes)
    db.commit()
    registry.invalidate()
    return {"slug": app.slug, **changes}


# ---------------------------------------------------------------- audit, notifications, health


@router.get("/audit")
def audit_log(limit: int = 100, before_id: int | None = None, action: str | None = None, user_id: uuid.UUID | None = None,
              view: SessionView = Depends(admin_session), db: Session = Depends(get_db)) -> list[dict]:
    q = select(AuditLog).order_by(AuditLog.id.desc()).limit(max(1, min(limit, 500)))
    if before_id:
        q = q.where(AuditLog.id < before_id)
    if action:
        q = q.where(AuditLog.action.startswith(action))
    if user_id:
        q = q.where((AuditLog.actor_id == user_id) | (AuditLog.target_id == str(user_id)))
    return [{"id": r.id, "at": r.at.isoformat(), "actor": r.actor_name, "action": r.action, "target_type": r.target_type,
             "target_id": r.target_id, "ip": r.ip, "detail": r.detail} for r in db.scalars(q)]


@router.post("/notifications", status_code=201)
def send_notification(body: NotificationIn, request: Request, view: SessionView = Depends(admin_session),
                      db: Session = Depends(get_db)) -> dict:
    n = Notification(user_id=body.user_id, title=body.title, body=body.body, app_slug=body.app_slug)
    db.add(n)
    audit.record(db, "notification.send", actor=_actor(view), target_type="notification", ip=client_ip(request),
                 detail={"to": str(body.user_id) if body.user_id else "everyone", "title": body.title})
    db.commit()
    return {"id": n.id}


async def _probe(client: httpx.AsyncClient, slug: str, url: str) -> dict:
    if not url:
        return {"app": slug, "reachable": None, "detail": "No health URL configured"}
    t0 = time.perf_counter()
    try:
        r = await client.get(url)
        ms = round((time.perf_counter() - t0) * 1000)
        body = {}
        try:
            body = r.json() if isinstance(r.json(), dict) else {}
        except ValueError:
            pass
        return {"app": slug, "reachable": True, "http_status": r.status_code, "latency_ms": ms, "detail": body}
    except httpx.HTTPError as e:
        return {"app": slug, "reachable": False, "detail": type(e).__name__}


def _badge(app: Application, probe: dict) -> str:
    if app.maintenance:
        return "maintenance"
    if app.status == "deploying":
        return "deploying"
    if probe["reachable"] is False:
        return "offline"
    if probe["reachable"] and (probe["http_status"] >= 500 or probe.get("latency_ms", 0) > 2000):
        return "degraded"
    detail = probe.get("detail") or {}
    if any(isinstance(v, str) and v.startswith("error") for v in detail.values()):
        return "degraded"  # e.g. Workforce reports {"database": "error: ..."}
    return "operational" if probe["reachable"] else "unknown"


@router.get("/health")
async def system_health(view: SessionView = Depends(admin_session), db: Session = Depends(get_db)) -> dict:
    apps = db.scalars(select(Application).order_by(Application.sort_order)).all()
    async with httpx.AsyncClient(timeout=get_settings().app_probe_timeout_seconds) as client:
        probes = await asyncio.gather(*[_probe(client, a.slug, a.health_url) for a in apps])
    by_slug = {p["app"]: p for p in probes}
    last_open = dict(db.execute(select(AppAccess.app_slug, func.max(AppAccess.last_accessed_at))
                                .group_by(AppAccess.app_slug)).all())
    return {
        "checked_at": utcnow().isoformat(),
        "apps": [{
            "slug": a.slug, "name": a.name, "badge": _badge(a, by_slug[a.slug]), **by_slug[a.slug],
            "last_opened_at": last_open[a.slug].isoformat() if last_open.get(a.slug) else None,
        } for a in apps],
        # Container CPU, memory and disk come from the read-only Docker socket proxy (added in Phase 6).
        "host": None,
    }
