from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

import jwt
from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import decode_token, hash_api_key
from app.models import ApiKey, Organisation, User


@dataclass
class Principal:
    user: Optional[User]
    org_id: str
    permissions: set[str]
    actor_type: str = "user"  # user|api
    api_key: Optional[ApiKey] = None

    @property
    def user_id(self) -> Optional[str]:
        return self.user.id if self.user else None

    @property
    def name(self) -> str:
        if self.user:
            return self.user.full_name
        return f"API key {self.api_key.name}" if self.api_key else "system"

    def can(self, perm: str) -> bool:
        return perm in self.permissions


def _auth_error(msg="Not authenticated"):
    return HTTPException(status.HTTP_401_UNAUTHORIZED, msg, headers={"WWW-Authenticate": "Bearer"})


def get_principal(request: Request, db: Session = Depends(get_db),
                  authorization: Optional[str] = Header(None),
                  x_api_key: Optional[str] = Header(None)) -> Principal:
    if x_api_key:
        key = db.scalar(select(ApiKey).where(ApiKey.key_hash == hash_api_key(x_api_key), ApiKey.revoked_at.is_(None)))
        if not key:
            raise _auth_error("Invalid API key")
        key.last_used_at = datetime.now(timezone.utc)
        db.commit()
        request.state.org_id = key.org_id
        return Principal(user=None, org_id=key.org_id, permissions=set(key.scopes or []), actor_type="api",
                         api_key=key)
    if not authorization or not authorization.lower().startswith("bearer "):
        raise _auth_error()
    try:
        payload = decode_token(authorization.split(" ", 1)[1])
    except jwt.PyJWTError:
        raise _auth_error("Invalid or expired token")
    user = db.get(User, payload.get("sub"))
    if not user or not user.is_active or user.deleted_at or user.token_version != payload.get("tv"):
        raise _auth_error("Session is no longer valid")
    org = db.get(Organisation, user.org_id)
    if not org or org.deleted_at:
        raise _auth_error("Organisation unavailable")
    request.state.org_id = user.org_id
    request.state.user_id = user.id
    return Principal(user=user, org_id=user.org_id, permissions={p.key for p in user.role.permissions})


def require(*perms: str):
    def dep(p: Principal = Depends(get_principal)) -> Principal:
        missing = [x for x in perms if not p.can(x)]
        if missing:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Missing permission: {', '.join(missing)}")
        return p
    return dep


def get_owned(db: Session, model, obj_id: str, org_id: str, soft_delete: bool = True):
    """Fetch a tenant-owned row; 404 if it belongs to another organisation (no existence leak)."""
    obj = db.get(model, obj_id)
    if obj is None or getattr(obj, "org_id", None) != org_id:
        raise HTTPException(404, f"{model.__name__} not found")
    if soft_delete and getattr(obj, "deleted_at", None):
        raise HTTPException(404, f"{model.__name__} not found")
    return obj
