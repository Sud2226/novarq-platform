from __future__ import annotations

from sqlalchemy.orm import Session

from .models import AuditLog


def record(db: Session, action: str, *, actor=None, target_type: str = "", target_id: str = "",
           ip: str = "", detail: dict | None = None) -> None:
    """Adds an audit entry to the current transaction. Never put passwords, tokens or secrets in `detail`."""
    db.add(AuditLog(
        actor_id=getattr(actor, "id", None),
        actor_name=getattr(actor, "username", "") or "",
        action=action,
        target_type=target_type,
        target_id=str(target_id or ""),
        ip=ip or "",
        detail=detail or {},
    ))
