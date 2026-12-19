"""What the launcher shows the signed-in user: their apps, favourites, recent activity and notifications."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import audit, registry, sessions
from ..db import get_db
from ..deps import client_ip, ready_session
from ..models import AppAccess, AuditLog, Favorite, Notification, User, utcnow
from ..sessions import SessionView

router = APIRouter(prefix="/auth/me", tags=["me"])


class ProfileIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    full_name: str | None = Field(default=None, max_length=200)
    email: EmailStr | None = None


@router.get("/apps")
def my_apps(view: SessionView = Depends(ready_session), db: Session = Depends(get_db)) -> list[dict]:
    last = {r.app_slug: r for r in db.scalars(select(AppAccess).where(AppAccess.user_id == view.user_id))}
    favs = set(db.scalars(select(Favorite.app_slug).where(Favorite.user_id == view.user_id)))
    out = []
    for a in registry.all_apps(db):
        level = view.level_for(a["slug"])
        if level is None or not a["visible"]:
            continue
        acc = last.get(a["slug"])
        out.append({
            "slug": a["slug"], "name": a["name"], "path": a["path_prefix"] + "/", "level": level,
            "status": "maintenance" if a["maintenance"] else a["status"], "favorite": a["slug"] in favs,
            "last_accessed_at": acc.last_accessed_at.isoformat() if acc else None,
            "open_count": acc.open_count if acc else 0,
        })
    return out


@router.put("/favorites/{slug}", status_code=204)
def add_favorite(slug: str, view: SessionView = Depends(ready_session), db: Session = Depends(get_db)) -> None:
    if view.level_for(slug) is None:
        raise HTTPException(404, "No such application")
    try:
        db.add(Favorite(user_id=view.user_id, app_slug=slug))
        db.commit()
    except IntegrityError:
        db.rollback()


@router.delete("/favorites/{slug}", status_code=204)
def remove_favorite(slug: str, view: SessionView = Depends(ready_session), db: Session = Depends(get_db)) -> None:
    fav = db.scalar(select(Favorite).where(Favorite.user_id == view.user_id, Favorite.app_slug == slug))
    if fav:
        db.delete(fav)
        db.commit()


@router.get("/activity")
def my_activity(limit: int = 50, view: SessionView = Depends(ready_session), db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(AuditLog).where(AuditLog.actor_id == view.user_id)
                      .order_by(AuditLog.id.desc()).limit(max(1, min(limit, 200))))
    opens = db.scalars(select(AppAccess).where(AppAccess.user_id == view.user_id)
                       .order_by(AppAccess.last_accessed_at.desc()))
    return {
        "events": [{"at": r.at.isoformat(), "action": r.action, "ip": r.ip} for r in rows],
        "recent_apps": [{"app": o.app_slug, "last_accessed_at": o.last_accessed_at.isoformat(), "open_count": o.open_count}
                        for o in opens],
    }


@router.get("/notifications")
def my_notifications(view: SessionView = Depends(ready_session), db: Session = Depends(get_db)) -> list[dict]:
    rows = db.scalars(select(Notification).where(or_(Notification.user_id == view.user_id, Notification.user_id.is_(None)))
                      .order_by(Notification.id.desc()).limit(100))
    return [{"id": n.id, "title": n.title, "body": n.body, "app": n.app_slug, "created_at": n.created_at.isoformat(),
             "read": n.read_at is not None} for n in rows]


@router.post("/notifications/{nid}/read", status_code=204)
def mark_read(nid: int, view: SessionView = Depends(ready_session), db: Session = Depends(get_db)) -> None:
    n = db.get(Notification, nid)
    if n is None or (n.user_id is not None and n.user_id != view.user_id):
        raise HTTPException(404, "Not found")
    if n.user_id is not None and n.read_at is None:  # broadcast notes stay unread for others
        n.read_at = utcnow()
        db.commit()


@router.patch("/profile")
def update_profile(body: ProfileIn, request: Request, view: SessionView = Depends(ready_session),
                   db: Session = Depends(get_db)) -> dict:
    user = db.get(User, view.user_id)
    changes = body.model_dump(exclude_unset=True)
    if "email" in changes and changes["email"]:
        changes["email"] = changes["email"].lower()
    for k, v in changes.items():
        setattr(user, k, v)
    audit.record(db, "profile.update", actor=user, target_type="user", target_id=user.id, ip=client_ip(request),
                 detail={"fields": sorted(changes)})
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "That email is already used by another account")
    sessions.clear_cache(user.id)
    return {"full_name": user.full_name, "email": user.email}
