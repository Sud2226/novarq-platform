"""Trigger dispatch: manual, scheduled (cron), email received, webhook, file uploaded, database event, API."""
from datetime import datetime, timezone
from typing import Optional

from croniter import croniter
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Workflow, WorkflowExecution, DigitalEmployee, Email, Document
from app.services.audit import audit
from app.services.usage import incr, enforce_limit

EVENT_TRIGGERS = {"email_received": "email", "file_uploaded": "file", "db_event": "event"}


def start_execution(db: Session, wf: Workflow, trigger_type: str, payload: Optional[dict] = None,
                    user_id: Optional[str] = None, actor_name: Optional[str] = None, enforce_status=True) -> WorkflowExecution:
    if not wf.current_version_id:
        raise HTTPException(400, "Workflow has no saved version")
    if enforce_status and trigger_type != "manual" and wf.status != "active":
        raise HTTPException(409, "Workflow is not active")
    if wf.status == "archived":
        raise HTTPException(409, "Workflow is archived")
    emp = db.get(DigitalEmployee, wf.digital_employee_id) if wf.digital_employee_id else None
    if emp and emp.status in ("paused", "inactive"):
        raise HTTPException(409, f"Digital employee {emp.name} is {emp.status}")
    enforce_limit(db, wf.org_id, "executions")
    payload = dict(payload or {})
    inputs = {p.get("name"): p.get("default") for p in (wf.input_params or []) if p.get("name")}
    inputs.update({k: v for k, v in (payload.get("inputs") or {}).items() if v not in (None, "")})
    payload["inputs"] = inputs
    ex = WorkflowExecution(org_id=wf.org_id, workflow_id=wf.id, version_id=wf.current_version_id,
                           digital_employee_id=wf.digital_employee_id, trigger_type=trigger_type,
                           trigger_payload=payload or {}, triggered_by=user_id, status="queued")
    db.add(ex)
    incr(db, wf.org_id, "executions")
    db.flush()
    audit(db, wf.org_id, "workflow.execution_started", user_id=user_id, actor_type="user" if user_id else "system",
          actor_name=actor_name, entity_type="workflow_execution", entity_id=ex.id,
          details={"workflow": wf.name, "trigger": trigger_type})
    db.commit()
    dispatch(ex.id)
    return ex


def dispatch(execution_id: str):
    if settings.execution_inline:
        from app.engine.executor import execute
        execute(execution_id)
    else:
        from app.worker import run_execution
        run_execution.delay(execution_id)


def dispatch_resume(execution_id: str, node_key: str, approved: bool, comment: Optional[str], decided_by: str):
    if settings.execution_inline:
        from app.engine.executor import resume_after_approval
        resume_after_approval(execution_id, node_key, approved, comment, decided_by)
    else:
        from app.worker import resume_execution
        resume_execution.delay(execution_id, node_key, approved, comment, decided_by)


def _matches(cond: dict, data: dict) -> bool:
    for k, v in (cond or {}).items():
        if v in (None, "", []):
            continue
        actual = data.get(k)
        if k.endswith("_contains"):
            field = k[:-9]
            if str(v).lower() not in str(data.get(field) or "").lower():
                return False
        elif isinstance(v, list):
            if actual not in v:
                return False
        elif str(actual).lower() != str(v).lower():
            return False
    return True


def _active(db: Session, org_id: str, trigger_type: str):
    return db.scalars(select(Workflow).where(Workflow.org_id == org_id, Workflow.trigger_type == trigger_type,
                                             Workflow.status == "active", Workflow.deleted_at.is_(None))).all()


def on_email(db: Session, em: Email) -> list[str]:
    started = []
    data = {"intent": em.intent, "subject": em.subject, "from": em.from_addr, "is_urgent": em.is_urgent,
            "has_attachments": bool(em.attachments)}
    for wf in _active(db, em.org_id, "email"):
        cond = dict(wf.trigger_config or {})
        if cond.pop("has_attachments", None) and not em.attachments:
            continue
        if _matches(cond, data):
            ex = start_execution(db, wf, "email", {"email_id": em.id, "subject": em.subject, "from": em.from_addr})
            started.append(ex.id)
    return started


def on_file(db: Session, doc: Document) -> list[str]:
    started = []
    for wf in _active(db, doc.org_id, "file"):
        exts = (wf.trigger_config or {}).get("extensions")
        if exts and not any(doc.filename.lower().endswith(e.strip()) for e in exts.split(",")):
            continue
        started.append(start_execution(db, wf, "file", {"document_id": doc.id, "filename": doc.filename}).id)
    return started


def emit_event(db: Session, org_id: str, event: str, payload: dict):
    """Database events (e.g. invoice.posted, lead.created) can trigger workflows; runs after commit via dispatch."""
    for wf in _active(db, org_id, "event"):
        if (wf.trigger_config or {}).get("event") == event:
            db.flush()
            ex = WorkflowExecution(org_id=org_id, workflow_id=wf.id, version_id=wf.current_version_id,
                                   digital_employee_id=wf.digital_employee_id, trigger_type="event",
                                   trigger_payload={"event": event, **payload}, status="queued")
            db.add(ex)
            db.flush()
            incr(db, org_id, "executions")
            # dispatched by the scheduler sweep (queued executions are picked up), avoiding nested runs here


def compute_next_run(wf: Workflow, base: Optional[datetime] = None) -> Optional[datetime]:
    cron = (wf.trigger_config or {}).get("cron")
    if wf.trigger_type != "schedule" or not cron or not croniter.is_valid(cron):
        return None
    return croniter(cron, base or datetime.now(timezone.utc)).get_next(datetime)


def run_due_schedules(db: Session) -> list[str]:
    now = datetime.now(timezone.utc)
    started = []
    due = db.scalars(select(Workflow).where(Workflow.trigger_type == "schedule", Workflow.status == "active",
                                            Workflow.deleted_at.is_(None), Workflow.next_run_at <= now)).all()
    for wf in due:
        wf.next_run_at = compute_next_run(wf, now)
        db.commit()
        try:
            started.append(start_execution(db, wf, "schedule", {"scheduled_at": now.isoformat()}).id)
        except HTTPException as e:
            audit(db, wf.org_id, "workflow.schedule_skipped", actor_type="system", entity_type="workflow",
                  entity_id=wf.id, details={"reason": e.detail}, commit=True)
    # pick up event-triggered executions queued inside other transactions
    for ex in db.scalars(select(WorkflowExecution).where(WorkflowExecution.status == "queued",
                                                         WorkflowExecution.trigger_type == "event")).all():
        dispatch(ex.id)
    return started
