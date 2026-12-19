from __future__ import annotations

from sqlalchemy.orm import Session

from .models import AuditLog


def audit(db: Session, tenant_id: str, action: str, entity_type: str, entity_id: str | None = None, user_id: str | None = None, **details) -> None:
    db.add(AuditLog(tenant_id=tenant_id, user_id=user_id, action=action, entity_type=entity_type, entity_id=entity_id, details=details))
