"""Documents (OCR workspace), emails, approvals, tasks."""
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File, Query, Form
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select, func, or_
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import Principal, get_principal, require, get_owned
from app.engine.triggers import on_email, on_file, dispatch_resume
from app.models import (Document, OcrResult, DocumentEvent, Email, OutboundEmail, Approval, AutomationTask, User,
                        Integration, WorkflowExecution, Department)
from app.services import storage
from app.services.audit import audit_p, notify
from app.services.documents import (store_document, process_document, correct_field, find_invoice_duplicates,
                                    compare_documents, add_event, LOW_CONFIDENCE)
from app.services.email_service import ingest_raw, draft_reply, send_outbound, poll_mailbox
from app.services.filecheck import validate_upload
from app.services.ocr import render_page_png
from app.services.usage import enforce_limit

router = APIRouter(tags=["content"])


# ================================================================= documents
def doc_out(d: Document, full=False, db: Session | None = None) -> dict:
    out = {"id": d.id, "filename": d.filename, "content_type": d.content_type, "size_bytes": d.size_bytes,
           "doc_type": d.doc_type, "classification_confidence": d.classification_confidence, "status": d.status,
           "page_count": d.page_count, "source": d.source, "email_id": d.email_id,
           "duplicate_of_id": d.duplicate_of_id, "error": d.error, "created_at": d.created_at,
           "reviewed_at": d.reviewed_at,
           "low_confidence_count": sum(1 for f in d.fields if f.value and f.confidence < LOW_CONFIDENCE),
           "invalid_count": sum(1 for f in d.fields if f.is_valid is False)}
    if full:
        out["fields"] = [{"id": f.id, "key": f.key, "label": f.label, "value": f.value,
                          "original_value": f.original_value, "confidence": f.confidence, "page": f.page,
                          "bbox": f.bbox, "is_valid": f.is_valid, "validation_message": f.validation_message,
                          "corrected": f.corrected_at is not None, "low_confidence": bool(f.value) and f.confidence < LOW_CONFIDENCE}
                         for f in d.fields]
        ocr = db.scalar(select(OcrResult).where(OcrResult.document_id == d.id))
        out["ocr"] = None if not ocr else {
            "engine": ocr.engine, "avg_confidence": ocr.avg_confidence, "processing_ms": ocr.processing_ms,
            "full_text": ocr.full_text, "tables": ocr.tables, "key_values": ocr.key_values,
            "pages": [{"page": p["page"], "method": p["method"], "words": len(p.get("words", []))} for p in ocr.pages]}
        out["history"] = [{"event": e.event, "details": e.details, "user_id": e.user_id, "created_at": e.created_at}
                          for e in db.scalars(select(DocumentEvent).where(DocumentEvent.document_id == d.id)
                                              .order_by(DocumentEvent.created_at))]
        out["previewable"] = d.filename.lower().rsplit(".", 1)[-1] in ("pdf", "png", "jpg", "jpeg", "tif", "tiff")
    return out


@router.post("/documents", status_code=201)
async def upload_document(request: Request, file: UploadFile = File(...), process: bool = Form(True),
                          doc_type: Optional[str] = Form(None),
                          p: Principal = Depends(require("documents.write")), db: Session = Depends(get_db)):
    enforce_limit(db, p.org_id, "documents")
    data = await file.read()
    ctype = validate_upload(file.filename or "file", data,
                            {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".docx", ".xlsx", ".csv"})
    doc = store_document(db, p.org_id, file.filename or "file", data, ctype, user_id=p.user_id)
    audit_p(db, p, "document.uploaded", "document", doc.id, {"filename": doc.filename}, request)
    db.commit()
    if process:
        try:
            process_document(db, doc, force_type=doc_type or None)
            db.commit()
        except Exception:
            db.commit()
    on_file(db, doc)
    db.refresh(doc)
    return doc_out(doc, True, db)


@router.get("/documents")
def list_documents(doc_type: Optional[str] = None, status: Optional[str] = None, q: Optional[str] = None,
                   limit: int = Query(100, le=500), p: Principal = Depends(require("documents.read")),
                   db: Session = Depends(get_db)):
    qq = select(Document).where(Document.org_id == p.org_id, Document.deleted_at.is_(None))
    if doc_type:
        qq = qq.where(Document.doc_type == doc_type)
    if status:
        qq = qq.where(Document.status == status)
    if q:
        qq = qq.where(Document.filename.ilike(f"%{q}%"))
    return [doc_out(d) for d in db.scalars(qq.order_by(Document.created_at.desc()).limit(limit))]


@router.get("/documents/{doc_id}")
def get_document(doc_id: str, p: Principal = Depends(require("documents.read")), db: Session = Depends(get_db)):
    d = get_owned(db, Document, doc_id, p.org_id)
    out = doc_out(d, True, db)
    out["duplicates"] = find_invoice_duplicates(db, d) if d.doc_type == "invoice" else []
    return out


@router.get("/documents/{doc_id}/pages/{page}")
def page_image(doc_id: str, page: int, p: Principal = Depends(require("documents.read")),
               db: Session = Depends(get_db)):
    d = get_owned(db, Document, doc_id, p.org_id)
    try:
        png = render_page_png(storage.get(d.storage_key), d.filename, page)
    except (ValueError, IndexError) as e:
        raise HTTPException(404, str(e))
    return Response(png, media_type="image/png", headers={"Cache-Control": "private, max-age=300"})


@router.get("/documents/{doc_id}/file")
def download_document(doc_id: str, p: Principal = Depends(require("documents.read")), db: Session = Depends(get_db)):
    d = get_owned(db, Document, doc_id, p.org_id)
    return Response(storage.get(d.storage_key), media_type=d.content_type,
                    headers={"Content-Disposition": f'attachment; filename="{d.filename}"'})


@router.post("/documents/{doc_id}/process")
def reprocess(doc_id: str, request: Request, doc_type: Optional[str] = None,
              p: Principal = Depends(require("documents.write")), db: Session = Depends(get_db)):
    d = get_owned(db, Document, doc_id, p.org_id)
    try:
        process_document(db, d, force_type=doc_type)
    except Exception as e:
        db.commit()
        raise HTTPException(422, f"Processing failed: {e}")
    audit_p(db, p, "document.processed", "document", d.id, {"doc_type": d.doc_type}, request)
    db.commit()
    db.refresh(d)
    return doc_out(d, True, db)


class FieldFix(BaseModel):
    value: str = Field(max_length=2000)


@router.patch("/documents/{doc_id}/fields/{field_id}")
def fix_field(doc_id: str, field_id: str, data: FieldFix, request: Request,
              p: Principal = Depends(require("documents.write")), db: Session = Depends(get_db)):
    d = get_owned(db, Document, doc_id, p.org_id)
    try:
        f = correct_field(db, d, field_id, data.value.strip(), p.user_id)
    except ValueError:
        raise HTTPException(404, "Field not found")
    audit_p(db, p, "document.field_corrected", "document", d.id, {"field": f.key}, request)
    db.commit()
    db.refresh(d)
    return doc_out(d, True, db)


@router.post("/documents/{doc_id}/review")
def mark_reviewed(doc_id: str, request: Request, p: Principal = Depends(require("documents.write")),
                  db: Session = Depends(get_db)):
    d = get_owned(db, Document, doc_id, p.org_id)
    d.status = "reviewed"
    d.reviewed_by, d.reviewed_at = p.user_id, datetime.now(timezone.utc)
    add_event(db, d, "reviewed", {}, p.user_id)
    audit_p(db, p, "document.reviewed", "document", d.id, None, request)
    db.commit()
    db.refresh(d)
    return doc_out(d, True, db)


@router.get("/documents/{doc_id}/compare/{other_id}")
def compare(doc_id: str, other_id: str, p: Principal = Depends(require("documents.read")),
            db: Session = Depends(get_db)):
    a = get_owned(db, Document, doc_id, p.org_id)
    b = get_owned(db, Document, other_id, p.org_id)
    return {"a": doc_out(a), "b": doc_out(b), "fields": compare_documents(a, b)}


@router.delete("/documents/{doc_id}")
def delete_document(doc_id: str, request: Request, p: Principal = Depends(require("documents.write")),
                    db: Session = Depends(get_db)):
    d = get_owned(db, Document, doc_id, p.org_id)
    d.deleted_at = datetime.now(timezone.utc)
    add_event(db, d, "deleted", {}, p.user_id)
    audit_p(db, p, "document.deleted", "document", d.id, None, request)
    db.commit()
    return {"ok": True}


# ================================================================= emails
def email_out(e: Email, full=False) -> dict:
    out = {"id": e.id, "from_addr": e.from_addr, "from_name": e.from_name, "to_addrs": e.to_addrs,
           "subject": e.subject, "received_at": e.received_at, "intent": e.intent, "category": e.category,
           "intent_confidence": e.intent_confidence, "is_urgent": e.is_urgent, "status": e.status,
           "attachments": e.attachments, "source": e.source, "routed_department_id": e.routed_department_id,
           "snippet": (e.body_text or "")[:160]}
    if full:
        out.update(body_text=e.body_text, draft_reply=e.draft_reply, extracted=e.extracted)
    return out


@router.get("/emails")
def list_emails(intent: Optional[str] = None, status: Optional[str] = None, urgent: Optional[bool] = None,
                limit: int = Query(100, le=500), p: Principal = Depends(require("emails.read")),
                db: Session = Depends(get_db)):
    q = select(Email).where(Email.org_id == p.org_id)
    if intent:
        q = q.where(Email.intent == intent)
    if status:
        q = q.where(Email.status == status)
    if urgent is not None:
        q = q.where(Email.is_urgent.is_(urgent))
    return [email_out(e) for e in db.scalars(q.order_by(Email.received_at.desc()).limit(limit))]


@router.post("/emails/import", status_code=201)
async def import_eml(request: Request, file: UploadFile = File(...), trigger_workflows: bool = Form(True),
                     p: Principal = Depends(require("emails.write")), db: Session = Depends(get_db)):
    data = await file.read()
    validate_upload(file.filename or "mail.eml", data, {".eml"})
    em, created = ingest_raw(db, p.org_id, data, source="import", user_id=p.user_id)
    audit_p(db, p, "email.imported", "email", em.id, {"subject": em.subject}, request)
    db.commit()
    started = on_email(db, em) if created and trigger_workflows else []
    db.refresh(em)
    return {"email": email_out(em, True), "created": created, "executions_started": started}


@router.post("/emails/sync/{integration_id}")
def sync_mailbox(integration_id: str, request: Request, p: Principal = Depends(require("emails.write")),
                 db: Session = Depends(get_db)):
    integ = get_owned(db, Integration, integration_id, p.org_id)
    try:
        new = poll_mailbox(db, integ)
        integ.status, integ.status_message = "connected", f"Synced {len(new)} new email(s)"
    except Exception as e:
        db.rollback()
        integ = db.get(Integration, integration_id)
        integ.status, integ.status_message = "error", str(e)[:500]
        db.commit()
        raise HTTPException(502, f"Mailbox sync failed: {e}")
    audit_p(db, p, "email.mailbox_synced", "integration", integ.id, {"new": len(new)}, request)
    db.commit()
    started = []
    for em in new:
        started += on_email(db, em)
    return {"new_emails": len(new), "executions_started": started}


@router.get("/emails/{email_id}")
def get_email(email_id: str, p: Principal = Depends(require("emails.read")), db: Session = Depends(get_db)):
    e = get_owned(db, Email, email_id, p.org_id)
    out = email_out(e, True)
    out["outbound"] = [{"id": o.id, "subject": o.subject, "status": o.status, "to": o.to_addrs, "body": o.body}
                       for o in db.scalars(select(OutboundEmail).where(OutboundEmail.in_reply_to_email_id == e.id))]
    out["executions"] = [{"id": x.id, "status": x.status, "workflow": x.workflow.name if x.workflow else None}
                         for x in db.scalars(select(WorkflowExecution).where(
                             WorkflowExecution.org_id == p.org_id,
                             WorkflowExecution.trigger_payload["email_id"].as_string() == e.id))]
    return out


@router.post("/emails/{email_id}/draft")
def make_draft(email_id: str, request: Request, p: Principal = Depends(require("emails.write")),
               db: Session = Depends(get_db)):
    e = get_owned(db, Email, email_id, p.org_id)
    body = draft_reply(e)
    out = OutboundEmail(org_id=p.org_id, to_addrs=[e.from_addr], subject=f"Re: {e.subject}", body=body,
                        in_reply_to_email_id=e.id)
    e.draft_reply = body
    db.add(out)
    db.flush()
    audit_p(db, p, "email.draft_created", "outbound_email", out.id, None, request)
    db.commit()
    return {"id": out.id, "subject": out.subject, "body": out.body, "to": out.to_addrs, "status": out.status}


class EmailPatch(BaseModel):
    status: Optional[str] = Field(None, pattern="^(new|processed|archived)$")
    routed_department_id: Optional[str] = None


@router.patch("/emails/{email_id}")
def patch_email(email_id: str, data: EmailPatch, request: Request, p: Principal = Depends(require("emails.write")),
                db: Session = Depends(get_db)):
    e = get_owned(db, Email, email_id, p.org_id)
    if data.routed_department_id:
        get_owned(db, Department, data.routed_department_id, p.org_id)
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(e, k, v)
    audit_p(db, p, "email.updated", "email", e.id, data.model_dump(exclude_unset=True), request)
    db.commit()
    return email_out(e)


@router.get("/outbound")
def list_outbound(p: Principal = Depends(require("emails.read")), db: Session = Depends(get_db)):
    rows = db.scalars(select(OutboundEmail).where(OutboundEmail.org_id == p.org_id)
                      .order_by(OutboundEmail.created_at.desc()).limit(100))
    return [{"id": o.id, "to": o.to_addrs, "subject": o.subject, "body": o.body, "status": o.status,
             "error": o.error, "attachments": [a.get("filename") for a in o.attachments or []],
             "created_at": o.created_at, "sent_at": o.sent_at} for o in rows]


class OutboundPatch(BaseModel):
    subject: Optional[str] = None
    body: Optional[str] = None
    to: Optional[list[str]] = None


@router.patch("/outbound/{out_id}")
def edit_outbound(out_id: str, data: OutboundPatch, p: Principal = Depends(require("emails.write")),
                  db: Session = Depends(get_db)):
    o = get_owned(db, OutboundEmail, out_id, p.org_id)
    if o.status not in ("draft", "failed"):
        raise HTTPException(409, "Only drafts can be edited")
    if data.subject is not None:
        o.subject = data.subject
    if data.body is not None:
        o.body = data.body
    if data.to is not None:
        o.to_addrs = data.to
    db.commit()
    return {"ok": True}


@router.post("/outbound/{out_id}/send")
def request_send(out_id: str, request: Request, p: Principal = Depends(require("emails.send")),
                 db: Session = Depends(get_db)):
    """Sending follows the email.send approval policy: creates an approval unless the policy is disabled."""
    from app.models import ApprovalPolicy
    o = get_owned(db, OutboundEmail, out_id, p.org_id)
    if o.status not in ("draft", "failed"):
        raise HTTPException(409, f"Email is {o.status}")
    pol = db.scalar(select(ApprovalPolicy).where(ApprovalPolicy.org_id == p.org_id, ApprovalPolicy.action == "email.send"))
    if pol is None or pol.requires_approval:
        a = Approval(org_id=p.org_id, title=f"Send email: {o.subject}", action="email.send",
                     description=f"To {', '.join(o.to_addrs)} (requested by {p.name})",
                     payload={"outbound_id": o.id, "to": o.to_addrs, "subject": o.subject, "body": o.body},
                     approver_role=pol.approver_role if pol else "approver")
        db.add(a)
        o.status = "pending_approval"
        db.flush()
        audit_p(db, p, "approval.requested", "approval", a.id, {"action": "email.send"}, request)
        db.commit()
        return {"status": "pending_approval", "approval_id": a.id}
    o.status = "approved"
    return _send(db, o, p, request)


def _send(db, o: OutboundEmail, p, request):
    try:
        send_outbound(db, o, [(a["filename"], storage.get(a["storage_key"])) for a in o.attachments or []])
        audit_p(db, p, "email.sent", "outbound_email", o.id, {"to": o.to_addrs}, request)
    except Exception as e:  # noqa
        o.error = str(e)
        o.status = "approved" if isinstance(e, RuntimeError) else "failed"
    db.commit()
    return {"status": o.status, "error": o.error}


# ================================================================= approvals
def appr_out(a: Approval) -> dict:
    return {"id": a.id, "title": a.title, "description": a.description, "action": a.action, "payload": a.payload,
            "status": a.status, "approver_role": a.approver_role, "execution_id": a.execution_id,
            "node_key": a.node_key, "created_at": a.created_at, "decided_at": a.decided_at,
            "decided_by": a.decider.full_name if a.decider else None, "comment": a.comment}


@router.get("/approvals")
def list_approvals(status: Optional[str] = "pending", p: Principal = Depends(require("approvals.read")),
                   db: Session = Depends(get_db)):
    q = select(Approval).where(Approval.org_id == p.org_id)
    if status and status != "all":
        q = q.where(Approval.status == status)
    return [appr_out(a) for a in db.scalars(q.order_by(Approval.created_at.desc()).limit(200))]


class Decision(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")
    comment: Optional[str] = Field(None, max_length=2000)


@router.post("/approvals/{appr_id}/decide")
def decide(appr_id: str, data: Decision, request: Request, p: Principal = Depends(require("approvals.decide")),
           db: Session = Depends(get_db)):
    a = get_owned(db, Approval, appr_id, p.org_id)
    if a.status != "pending":
        raise HTTPException(409, f"Approval already {a.status}")
    role = p.user.role.key if p.user else None
    if a.approver_role and role not in (a.approver_role, "org_admin", "super_admin"):
        raise HTTPException(403, f"This approval requires the role '{a.approver_role}'")
    approved = data.decision == "approve"
    a.status = "approved" if approved else "rejected"
    a.decided_by, a.decided_at, a.comment = p.user_id, datetime.now(timezone.utc), data.comment
    audit_p(db, p, f"approval.{a.status}", "approval", a.id, {"title": a.title, "comment": data.comment}, request)
    db.commit()
    result = {}
    if a.execution_id:
        dispatch_resume(a.execution_id, a.node_key, approved, data.comment, p.name)
    elif a.action == "email.send":
        o = db.get(OutboundEmail, (a.payload or {}).get("outbound_id"))
        if o and o.org_id == p.org_id:
            if approved:
                o.status = "approved"
                result = _send(db, o, p, request)
            else:
                o.status = "rejected"
                db.commit()
    db.refresh(a)
    return appr_out(a) | {"result": result}


# ================================================================= tasks
class TaskIn(BaseModel):
    title: str = Field(min_length=2, max_length=250)
    description: Optional[str] = None
    priority: str = Field("medium", pattern="^(low|medium|high)$")
    assignee_id: Optional[str] = None
    due_at: Optional[datetime] = None


class TaskPatch(BaseModel):
    status: Optional[str] = Field(None, pattern="^(open|in_progress|done|cancelled)$")
    priority: Optional[str] = Field(None, pattern="^(low|medium|high)$")
    assignee_id: Optional[str] = None
    title: Optional[str] = None
    description: Optional[str] = None


def task_out(t: AutomationTask) -> dict:
    return {"id": t.id, "title": t.title, "description": t.description, "status": t.status, "priority": t.priority,
            "assignee_id": t.assignee_id, "assignee": t.assignee.full_name if t.assignee else None,
            "digital_employee_id": t.digital_employee_id, "execution_id": t.execution_id,
            "related_type": t.related_type, "related_id": t.related_id, "due_at": t.due_at,
            "completed_at": t.completed_at, "created_at": t.created_at}


@router.get("/tasks")
def list_tasks(status: Optional[str] = None, mine: bool = False, p: Principal = Depends(require("tasks.read")),
               db: Session = Depends(get_db)):
    q = select(AutomationTask).where(AutomationTask.org_id == p.org_id)
    if status:
        q = q.where(AutomationTask.status == status)
    if mine:
        q = q.where(AutomationTask.assignee_id == p.user_id)
    return [task_out(t) for t in db.scalars(q.order_by(AutomationTask.created_at.desc()).limit(300))]


@router.post("/tasks", status_code=201)
def create_task(data: TaskIn, request: Request, p: Principal = Depends(require("tasks.write")),
                db: Session = Depends(get_db)):
    if data.assignee_id:
        get_owned(db, User, data.assignee_id, p.org_id)
    t = AutomationTask(org_id=p.org_id, **data.model_dump())
    db.add(t)
    db.flush()
    audit_p(db, p, "task.created", "task", t.id, None, request)
    db.commit()
    db.refresh(t)
    return task_out(t)


@router.patch("/tasks/{task_id}")
def update_task(task_id: str, data: TaskPatch, request: Request, p: Principal = Depends(require("tasks.write")),
                db: Session = Depends(get_db)):
    t = get_owned(db, AutomationTask, task_id, p.org_id)
    upd = data.model_dump(exclude_unset=True)
    if upd.get("assignee_id"):
        get_owned(db, User, upd["assignee_id"], p.org_id)
    for k, v in upd.items():
        setattr(t, k, v)
    if upd.get("status") == "done":
        t.completed_at = datetime.now(timezone.utc)
    audit_p(db, p, "task.updated", "task", t.id, upd, request)
    db.commit()
    db.refresh(t)
    return task_out(t)
