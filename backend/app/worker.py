"""Background worker: follow-up reminders and approval expiry.

Run: celery -A app.worker worker --beat --loglevel=info
"""
import logging
from datetime import timedelta

from celery import Celery
from sqlalchemy import select, update

from . import audit
from .config import get_settings
from .db import close_session, new_session, set_tenant_context
from .models import Activity, AIActionApproval, Tenant
from .services.crm import now

log = logging.getLogger("leadpilot.worker")
celery = Celery("leadpilot", broker=get_settings().redis_url, backend=get_settings().redis_url)
celery.conf.beat_schedule = {
    "reminders": {"task": "app.worker.send_due_reminders", "schedule": 300.0},
    "expire-approvals": {"task": "app.worker.expire_approvals", "schedule": 900.0},
}
celery.conf.timezone = "UTC"


def _tenants(db):
    return list(db.scalars(select(Tenant.id).where(Tenant.status == "active")))


@celery.task
def send_due_reminders(window_minutes: int = 30) -> int:
    """Marks activities due soon (or overdue) as reminded. Delivery channel (push/email/WhatsApp)
    is a Phase 2 integration; for now reminders are logged and audited, and clients poll
    /activities?view=today and /dashboard/follow-ups."""
    db = new_session()
    sent = 0
    try:
        for tid in _tenants(db):
            set_tenant_context(db, tid)
            due = list(db.scalars(select(Activity).where(
                Activity.tenant_id == tid, Activity.completed_at.is_(None), Activity.reminder_sent_at.is_(None),
                Activity.due_at.is_not(None), Activity.due_at < now() + timedelta(minutes=window_minutes),
            ).limit(500)))
            for a in due:
                a.reminder_sent_at = now()
                log.info("reminder tenant=%s activity=%s assignee=%s due=%s", tid, a.id, a.assigned_to, a.due_at)
                audit.record(db, tenant_id=tid, actor_id=None, actor_type="system", action="activity.reminder_sent", entity_type="activity", entity_id=a.id)
            db.commit()
            sent += len(due)
    finally:
        close_session(db)
    return sent


@celery.task
def expire_approvals() -> int:
    db = new_session()
    n = 0
    try:
        for tid in _tenants(db):
            set_tenant_context(db, tid)
            res = db.execute(update(AIActionApproval).where(AIActionApproval.tenant_id == tid, AIActionApproval.status == "pending", AIActionApproval.expires_at < now()).values(status="expired"))
            db.commit()
            n += res.rowcount or 0
    finally:
        close_session(db)
    return n
