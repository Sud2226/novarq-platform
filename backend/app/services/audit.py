from typing import Optional
from sqlalchemy.orm import Session
from app.models import AuditLog, Notification


def audit(db: Session, org_id: Optional[str], action: str, *, user_id: Optional[str] = None, actor_type="user",
          actor_name: Optional[str] = None, entity_type: Optional[str] = None, entity_id: Optional[str] = None,
          details: Optional[dict] = None, ip: Optional[str] = None, commit: bool = False):
    db.add(AuditLog(org_id=org_id, user_id=user_id, actor_type=actor_type, actor_name=actor_name, action=action,
                    entity_type=entity_type, entity_id=entity_id, details=details or {}, ip_address=ip))
    if commit:
        db.commit()


def audit_p(db: Session, principal, action: str, entity_type=None, entity_id=None, details=None, request=None):
    audit(db, principal.org_id, action, user_id=principal.user_id, actor_type=principal.actor_type,
          actor_name=principal.name, entity_type=entity_type, entity_id=entity_id, details=details,
          ip=request.client.host if request is not None and request.client else None)


def notify(db: Session, org_id: str, title: str, body: str = "", link: str = "", user_id=None, level="info"):
    db.add(Notification(org_id=org_id, user_id=user_id, title=title, body=body, link=link, level=level))
