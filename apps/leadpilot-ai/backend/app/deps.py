import uuid
from dataclasses import dataclass

import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db, set_tenant_context
from .models import Membership, User
from .security import decode_access_token

bearer = HTTPBearer(auto_error=False)

ROLE_RANK = {"rep": 1, "manager": 2, "admin": 3, "owner": 4}


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    try:
        payload = decode_access_token(creds.credentials)
        user_id = uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")
    user = db.get(User, user_id)
    if user is None or user.status != "active":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not active")
    return user


@dataclass
class Ctx:
    """Authenticated request context. tenant_id comes from a verified membership, never from the client alone."""

    db: Session
    user: User
    tenant_id: uuid.UUID
    role: str

    @property
    def rank(self) -> int:
        return ROLE_RANK[self.role]

    def at_least(self, role: str) -> bool:
        return self.rank >= ROLE_RANK[role]

    @property
    def sees_all(self) -> bool:
        """Managers and above see the whole team pipeline; reps see their own records."""
        return self.at_least("manager")


def get_ctx(
    x_workspace_id: str | None = Header(default=None, alias="X-Workspace-Id"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Ctx:
    q = select(Membership).where(Membership.user_id == user.id, Membership.status == "active")
    if x_workspace_id:
        try:
            wid = uuid.UUID(x_workspace_id)
        except ValueError:
            raise HTTPException(400, "Invalid X-Workspace-Id")
        q = q.where(Membership.tenant_id == wid)
    m = db.scalars(q.order_by(Membership.created_at)).first()
    if m is None:
        # Same answer whether the workspace exists or not: no tenant enumeration.
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No access to this workspace")
    set_tenant_context(db, m.tenant_id)
    return Ctx(db=db, user=user, tenant_id=m.tenant_id, role=m.role)


def require_role(min_role: str):
    def dep(ctx: Ctx = Depends(get_ctx)) -> Ctx:
        if not ctx.at_least(min_role):
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Requires {min_role} role or higher")
        return ctx

    return dep
