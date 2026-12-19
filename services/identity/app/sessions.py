"""Server-side sessions, plus a short-lived cache so the gateway check doesn't hit the database on every request."""
from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .config import get_settings
from .models import AppGrant, PlatformSession, User, utcnow
from .security import hash_token, new_token


def aware(dt: datetime | None) -> datetime | None:
    """SQLite returns naive datetimes; treat them as UTC."""
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def iso(dt: datetime | None) -> str | None:
    """A timestamp for the API, always with its UTC offset, so browsers don't read it as local time."""
    return aware(dt).isoformat() if dt is not None else None


@dataclass
class SessionView:
    token_hash: str
    csrf_token: str
    expires_at: datetime
    user_id: uuid.UUID
    username: str
    full_name: str
    email: str | None
    platform_role: str
    must_change_password: bool
    grants: dict[str, str] = field(default_factory=dict)

    def level_for(self, app_slug: str) -> str | None:
        if self.platform_role == "super_admin":
            return "admin"
        return self.grants.get(app_slug)

    @property
    def is_admin(self) -> bool:
        return self.platform_role in ("super_admin", "platform_admin")


_cache: dict[str, tuple[float, SessionView]] = {}
_lock = threading.Lock()


def clear_cache(user_id: uuid.UUID | None = None) -> None:
    with _lock:
        if user_id is None:
            _cache.clear()
        else:
            for k in [k for k, (_, v) in _cache.items() if v.user_id == user_id]:
                _cache.pop(k, None)


def create(db: Session, user: User, *, ip: str, user_agent: str) -> tuple[str, PlatformSession]:
    s = get_settings()
    token = new_token()
    now = utcnow()
    row = PlatformSession(
        token_hash=hash_token(token), user_id=user.id, csrf_token=new_token(), created_at=now, last_seen_at=now,
        expires_at=now + timedelta(hours=s.session_absolute_hours), ip=ip[:64], user_agent=user_agent[:300],
    )
    db.add(row)
    return token, row


def _snapshot(db: Session, row: PlatformSession, user: User) -> SessionView:
    grants = {g.app_slug: g.level for g in db.scalars(select(AppGrant).where(AppGrant.user_id == user.id))}
    return SessionView(
        token_hash=row.token_hash, csrf_token=row.csrf_token, expires_at=aware(row.expires_at), user_id=user.id,
        username=user.username, full_name=user.full_name, email=user.email, platform_role=user.platform_role,
        must_change_password=user.must_change_password, grants=grants,
    )


def load(db: Session, token: str | None, *, use_cache: bool = True) -> SessionView | None:
    """The live session for a cookie value, or None. Ends idle and expired sessions."""
    if not token:
        return None
    s = get_settings()
    th = hash_token(token)
    now_m = time.monotonic()
    if use_cache:
        with _lock:
            hit = _cache.get(th)
        if hit and hit[0] > now_m and hit[1].expires_at > utcnow():
            return hit[1]
    row = db.get(PlatformSession, th)
    if row is None or row.revoked_at is not None:
        return None
    now = utcnow()
    if aware(row.expires_at) <= now or now - aware(row.last_seen_at) > timedelta(minutes=s.session_idle_minutes):
        row.revoked_at = now
        db.commit()
        return None
    user = db.get(User, row.user_id)
    if user is None or user.status != "active":
        return None
    # Slide the idle window, at most once a minute per session.
    if now - aware(row.last_seen_at) > timedelta(seconds=60):
        row.last_seen_at = now
        db.commit()
    view = _snapshot(db, row, user)
    with _lock:
        _cache[th] = (now_m + s.session_cache_seconds, view)
    return view


def revoke(db: Session, token_hash: str) -> None:
    db.execute(update(PlatformSession).where(PlatformSession.token_hash == token_hash, PlatformSession.revoked_at.is_(None))
               .values(revoked_at=utcnow()))
    with _lock:
        _cache.pop(token_hash, None)


def revoke_all(db: Session, user_id: uuid.UUID, *, except_hash: str | None = None) -> int:
    q = update(PlatformSession).where(PlatformSession.user_id == user_id, PlatformSession.revoked_at.is_(None))
    if except_hash:
        q = q.where(PlatformSession.token_hash != except_hash)
    n = db.execute(q.values(revoked_at=utcnow())).rowcount or 0
    clear_cache(user_id)
    return n
