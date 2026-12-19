"""Data retention: per-organisation retention_days (settings) purges old execution logs, emails and documents."""
from datetime import datetime, timedelta, timezone
from sqlalchemy import select, delete
from sqlalchemy.orm import Session
from app.models import Organisation, ExecutionLog, Email, Document
from app.services import storage
from app.services.audit import audit


def apply_all(db: Session) -> dict:
    result = {}
    for org in db.scalars(select(Organisation).where(Organisation.deleted_at.is_(None))).all():
        days = int((org.settings or {}).get("retention_days") or 0)
        if days <= 0:
            continue
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        logs = db.execute(delete(ExecutionLog).where(ExecutionLog.org_id == org.id,
                                                     ExecutionLog.created_at < cutoff)).rowcount
        emails = db.execute(delete(Email).where(Email.org_id == org.id, Email.received_at < cutoff)).rowcount
        docs = db.scalars(select(Document).where(Document.org_id == org.id, Document.created_at < cutoff,
                                                 Document.deleted_at.is_(None))).all()
        for d in docs:
            storage.delete(d.storage_key)
            d.deleted_at = datetime.now(timezone.utc)
        result[org.id] = {"logs": logs, "emails": emails, "documents": len(docs)}
        audit(db, org.id, "retention.applied", actor_type="system", details=result[org.id])
        db.commit()
    return result
