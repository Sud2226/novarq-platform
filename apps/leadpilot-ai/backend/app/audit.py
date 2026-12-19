import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy.inspection import inspect

from .models import AuditLog


def to_jsonable(v):
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, uuid.UUID):
        return str(v)
    return v


def snapshot(obj) -> dict:
    return {c.key: to_jsonable(getattr(obj, c.key)) for c in inspect(obj).mapper.column_attrs}


def record(db, *, tenant_id, actor_id, action, entity_type, entity_id=None, before=None, after=None, actor_type="user"):
    """Append-only audit entry. The DB role can't UPDATE/DELETE audit rows (see migration)."""
    db.add(
        AuditLog(
            tenant_id=tenant_id,
            actor_id=actor_id,
            actor_type=actor_type,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            before_data=before,
            after_data=after,
        )
    )
