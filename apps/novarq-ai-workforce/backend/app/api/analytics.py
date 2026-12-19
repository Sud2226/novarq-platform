"""Dashboard, workforce overview, reports & analytics, audit logs, business records. All computed from the DB."""
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import select, func, case, cast, Date
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import Principal, require, get_owned
from app.models import (DigitalEmployee, Workflow, WorkflowExecution, Document, Approval, AutomationTask, AuditLog,
                        Email, VendorInvoice, Lead, Report, Organisation, User)
from app.services import storage

router = APIRouter(tags=["analytics"])


def _count(db, model, *conds):
    return db.scalar(select(func.count()).select_from(model).where(*conds)) or 0


def hours_saved(db: Session, org_id: str, since: Optional[datetime] = None) -> float:
    """Succeeded executions x minutes-of-human-effort configured on the responsible digital employee."""
    q = (select(func.coalesce(func.sum(func.coalesce(DigitalEmployee.hourly_minutes_saved, 5)), 0))
         .select_from(WorkflowExecution)
         .outerjoin(DigitalEmployee, DigitalEmployee.id == WorkflowExecution.digital_employee_id)
         .where(WorkflowExecution.org_id == org_id, WorkflowExecution.status == "succeeded"))
    if since:
        q = q.where(WorkflowExecution.created_at >= since)
    return round((db.scalar(q) or 0) / 60, 1)


@router.get("/dashboard/summary")
def summary(p: Principal = Depends(require("reports.read")), db: Session = Depends(get_db)):
    o = p.org_id
    ex = WorkflowExecution
    return {
        "total_digital_employees": _count(db, DigitalEmployee, DigitalEmployee.org_id == o, DigitalEmployee.deleted_at.is_(None)),
        "active_bots": _count(db, DigitalEmployee, DigitalEmployee.org_id == o, DigitalEmployee.status == "active",
                              DigitalEmployee.deleted_at.is_(None)),
        "active_workflows": _count(db, Workflow, Workflow.org_id == o, Workflow.status == "active", Workflow.deleted_at.is_(None)),
        "workflows_executed": _count(db, ex, ex.org_id == o),
        "successful_executions": _count(db, ex, ex.org_id == o, ex.status == "succeeded"),
        "failed_executions": _count(db, ex, ex.org_id == o, ex.status == "failed"),
        "running_executions": _count(db, ex, ex.org_id == o, ex.status.in_(["queued", "running", "waiting_approval"])),
        "documents_processed": _count(db, Document, Document.org_id == o, Document.status.in_(["processed", "reviewed"]),
                                      Document.deleted_at.is_(None)),
        "pending_approvals": _count(db, Approval, Approval.org_id == o, Approval.status == "pending"),
        "tasks_completed": _count(db, AutomationTask, AutomationTask.org_id == o, AutomationTask.status == "done"),
        "open_tasks": _count(db, AutomationTask, AutomationTask.org_id == o, AutomationTask.status.in_(["open", "in_progress"])),
        "emails_received": _count(db, Email, Email.org_id == o),
        "estimated_hours_saved": hours_saved(db, o),
    }


@router.get("/dashboard/trends")
def trends(days: int = Query(14, ge=1, le=180), p: Principal = Depends(require("reports.read")),
           db: Session = Depends(get_db)):
    since = (datetime.now(timezone.utc) - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    ex = WorkflowExecution
    day = cast(ex.created_at, Date)
    rows = db.execute(select(day, func.count(), func.sum(case((ex.status == "succeeded", 1), else_=0)),
                             func.sum(case((ex.status == "failed", 1), else_=0)))
                      .where(ex.org_id == p.org_id, ex.created_at >= since).group_by(day)).all()
    dday = cast(Document.created_at, Date)
    docs = dict(db.execute(select(dday, func.count()).where(Document.org_id == p.org_id, Document.created_at >= since)
                           .group_by(dday)).all())
    by = {r[0]: r for r in rows}
    out = []
    for i in range(days):
        d = (since + timedelta(days=i)).date()
        r = by.get(d)
        out.append({"date": d.isoformat(), "executions": r[1] if r else 0, "succeeded": (r[2] or 0) if r else 0,
                    "failed": (r[3] or 0) if r else 0, "documents": docs.get(d, 0)})
    return out


@router.get("/dashboard/activity")
def activity(p: Principal = Depends(require("reports.read")), db: Session = Depends(get_db)):
    live = db.scalars(select(WorkflowExecution).where(
        WorkflowExecution.org_id == p.org_id,
        WorkflowExecution.status.in_(["queued", "running", "waiting_approval"])).order_by(WorkflowExecution.created_at.desc()).limit(10)).all()
    recent = db.scalars(select(AuditLog).where(AuditLog.org_id == p.org_id).order_by(AuditLog.created_at.desc()).limit(15)).all()
    return {"live": [{"id": x.id, "workflow": x.workflow.name if x.workflow else None, "status": x.status,
                      "started_at": x.started_at, "created_at": x.created_at} for x in live],
            "recent": [{"id": a.id, "action": a.action, "actor": a.actor_name, "actor_type": a.actor_type,
                        "entity_type": a.entity_type, "entity_id": a.entity_id, "created_at": a.created_at}
                       for a in recent]}


@router.get("/workforce/overview")
def workforce(p: Principal = Depends(require("employees.read")), db: Session = Depends(get_db)):
    from app.api.workforce import employee_stats, emp_out
    emps = db.scalars(select(DigitalEmployee).where(DigitalEmployee.org_id == p.org_id,
                                                    DigitalEmployee.deleted_at.is_(None))).all()
    st = employee_stats(db, [e.id for e in emps])
    items = []
    for e in emps:
        o = emp_out(e, st)
        o["hours_saved"] = round(o["stats"].get("succeeded", 0) * e.hourly_minutes_saved / 60, 1)
        items.append(o)
    by_status = {}
    for e in emps:
        by_status[e.status] = by_status.get(e.status, 0) + 1
    org = db.get(Organisation, p.org_id)
    rate = (org.settings or {}).get("hourly_cost_inr", 400)
    total_hours = hours_saved(db, p.org_id)
    return {"employees": items, "by_status": by_status, "hours_saved": total_hours,
            "estimated_savings_inr": round(total_hours * rate), "hourly_cost_inr": rate}


@router.get("/reports/analytics")
def analytics(days: int = Query(30, ge=1, le=365), p: Principal = Depends(require("reports.read")),
              db: Session = Depends(get_db)):
    since = datetime.now(timezone.utc) - timedelta(days=days)
    ex = WorkflowExecution
    by_wf = db.execute(select(Workflow.name, func.count(), func.sum(case((ex.status == "succeeded", 1), else_=0)),
                              func.avg(ex.duration_ms))
                       .join(Workflow, Workflow.id == ex.workflow_id)
                       .where(ex.org_id == p.org_id, ex.created_at >= since).group_by(Workflow.name)).all()
    docs = db.execute(select(func.coalesce(Document.doc_type, "unprocessed"), func.count())
                      .where(Document.org_id == p.org_id, Document.created_at >= since, Document.deleted_at.is_(None))
                      .group_by(Document.doc_type)).all()
    intents = db.execute(select(func.coalesce(Email.intent, "unknown"), func.count())
                         .where(Email.org_id == p.org_id, Email.received_at >= since).group_by(Email.intent)).all()
    inv = db.execute(select(func.count(), func.coalesce(func.sum(VendorInvoice.total_amount), 0),
                            func.coalesce(func.sum(VendorInvoice.tax_amount), 0))
                     .where(VendorInvoice.org_id == p.org_id, VendorInvoice.created_at >= since)).one()
    leads = db.execute(select(Lead.status, func.count()).where(Lead.org_id == p.org_id, Lead.created_at >= since)
                       .group_by(Lead.status)).all()
    corrected = db.execute(select(func.count()).select_from(Document)
                           .where(Document.org_id == p.org_id, Document.status == "reviewed")).scalar()
    return {
        "by_workflow": [{"workflow": n, "executions": c, "succeeded": s or 0,
                         "success_rate": round(100 * (s or 0) / c, 1) if c else None,
                         "avg_duration_ms": int(a) if a else None} for n, c, s, a in by_wf],
        "documents_by_type": [{"type": t, "count": c} for t, c in docs],
        "emails_by_intent": [{"intent": t, "count": c} for t, c in intents],
        "invoices": {"count": inv[0], "total_amount": float(inv[1]), "tax_amount": float(inv[2])},
        "leads_by_status": [{"status": s, "count": c} for s, c in leads],
        "documents_reviewed": corrected, "hours_saved": hours_saved(db, p.org_id, since),
    }


@router.get("/reports")
def list_reports(p: Principal = Depends(require("reports.read")), db: Session = Depends(get_db)):
    return [{"id": r.id, "name": r.name, "kind": r.kind, "filename": r.filename, "summary": r.summary,
             "execution_id": r.execution_id, "created_at": r.created_at}
            for r in db.scalars(select(Report).where(Report.org_id == p.org_id).order_by(Report.created_at.desc()).limit(100))]


@router.get("/reports/{report_id}/download")
def download_report(report_id: str, p: Principal = Depends(require("reports.read")), db: Session = Depends(get_db)):
    r = get_owned(db, Report, report_id, p.org_id, soft_delete=False)
    return Response(storage.get(r.storage_key),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{r.filename}"'})


@router.get("/records/invoices")
def invoices(p: Principal = Depends(require("reports.read")), db: Session = Depends(get_db)):
    return [{"id": v.id, "invoice_number": v.invoice_number, "invoice_date": v.invoice_date,
             "vendor_name": v.vendor_name, "vendor_gstin": v.vendor_gstin,
             "subtotal": float(v.subtotal) if v.subtotal is not None else None,
             "tax_amount": float(v.tax_amount) if v.tax_amount is not None else None,
             "total_amount": float(v.total_amount) if v.total_amount is not None else None, "status": v.status,
             "confirmation_ref": v.confirmation_ref, "document_id": v.document_id, "execution_id": v.execution_id,
             "created_at": v.created_at}
            for v in db.scalars(select(VendorInvoice).where(VendorInvoice.org_id == p.org_id)
                                .order_by(VendorInvoice.created_at.desc()).limit(300))]


@router.get("/records/leads")
def leads(p: Principal = Depends(require("reports.read")), db: Session = Depends(get_db)):
    return [{"id": l.id, "name": l.name, "email": l.email, "phone": l.phone, "company": l.company,
             "requirement": l.requirement, "status": l.status, "score": l.score,
             "assigned_to": l.assignee.full_name if l.assignee else None, "created_at": l.created_at}
            for l in db.scalars(select(Lead).where(Lead.org_id == p.org_id).order_by(Lead.created_at.desc()).limit(300))]


@router.get("/audit-logs")
def audit_logs(action: Optional[str] = None, entity_type: Optional[str] = None, actor_type: Optional[str] = None,
               limit: int = Query(100, le=500), offset: int = 0, p: Principal = Depends(require("audit.read")),
               db: Session = Depends(get_db)):
    q = select(AuditLog).where(AuditLog.org_id == p.org_id)
    if action:
        q = q.where(AuditLog.action.ilike(f"%{action}%"))
    if entity_type:
        q = q.where(AuditLog.entity_type == entity_type)
    if actor_type:
        q = q.where(AuditLog.actor_type == actor_type)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.order_by(AuditLog.created_at.desc()).limit(limit).offset(offset)).all()
    return {"total": total, "items": [{"id": a.id, "action": a.action, "actor_name": a.actor_name,
                                       "actor_type": a.actor_type, "entity_type": a.entity_type,
                                       "entity_id": a.entity_id, "details": a.details, "ip_address": a.ip_address,
                                       "created_at": a.created_at} for a in rows]}
