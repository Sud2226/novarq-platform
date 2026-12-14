"""Celery worker + beat schedule (scheduled workflows, mailbox polling, data retention)."""
from celery import Celery
from app.core.config import settings

celery = Celery("novarq", broker=settings.redis_url, backend=settings.redis_url)
celery.conf.update(task_acks_late=True, worker_prefetch_multiplier=1, task_track_started=True,
                   beat_schedule={
                       "schedules": {"task": "app.worker.scan_schedules", "schedule": 30.0},
                       "mailboxes": {"task": "app.worker.poll_mailboxes", "schedule": 300.0},
                       "retention": {"task": "app.worker.apply_retention", "schedule": 3600.0 * 6},
                   })


@celery.task(name="app.worker.run_execution")
def run_execution(execution_id: str):
    from app.engine.executor import execute
    execute(execution_id)


@celery.task(name="app.worker.resume_execution")
def resume_execution(execution_id, node_key, approved, comment, decided_by):
    from app.engine.executor import resume_after_approval
    resume_after_approval(execution_id, node_key, approved, comment, decided_by)


@celery.task(name="app.worker.scan_schedules")
def scan_schedules():
    from app.core.db import SessionLocal
    from app.engine.triggers import run_due_schedules
    db = SessionLocal()
    try:
        return run_due_schedules(db)
    finally:
        db.close()


@celery.task(name="app.worker.poll_mailboxes")
def poll_mailboxes():
    from sqlalchemy import select
    from datetime import datetime, timezone
    from app.core.db import SessionLocal
    from app.models import Integration
    from app.services.email_service import poll_mailbox
    from app.engine.triggers import on_email
    db = SessionLocal()
    try:
        for integ in db.scalars(select(Integration).where(Integration.type.in_(["imap", "gmail", "outlook"]),
                                                          Integration.status == "connected",
                                                          Integration.deleted_at.is_(None))).all():
            try:
                new = poll_mailbox(db, integ)
                db.commit()
                for em in new:
                    on_email(db, em)
            except Exception as e:  # noqa
                db.rollback()
                integ.status_message = f"Poll failed: {e}"
                integ.last_checked_at = datetime.now(timezone.utc)
                db.commit()
    finally:
        db.close()


@celery.task(name="app.worker.apply_retention")
def apply_retention():
    from app.core.db import SessionLocal
    from app.services.retention import apply_all
    db = SessionLocal()
    try:
        return apply_all(db)
    finally:
        db.close()
