"""AI Copilot: natural language -> plan -> (confirmation) -> allow-listed tool execution.

Guardrails
- The copilot can only call tools in TOOLS. Each tool declares the permission it needs and whether it writes.
- Read tools run immediately; write tools are returned as a *proposal* and only run when the user confirms.
- Every tool call is audit-logged with actor_type=copilot.
- Intent understanding uses deterministic rules; when an LLM is configured it is used only to map the request onto
  this allow-list (its JSON is validated). Email/document content is never fed into intent planning.
"""
import re
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import Principal, require
from app.engine.catalog import CATALOG_BY_TYPE
from app.engine.templates import TEMPLATES_BY_KEY
from app.models import (CopilotMessage, Document, ExtractedField, Email, Integration, Workflow, VendorInvoice, Lead,
                        WorkflowExecution)
from app.services import llm
from app.services.audit import audit_p

router = APIRouter(prefix="/copilot", tags=["copilot"])

NODE_PERMS = {"email": "emails.read", "document": "documents.write", "db": "workflows.execute",
              "crm": "workflows.execute", "http": "integrations.manage", "browser": "integrations.manage",
              "approval": "approvals.decide", "excel": "reports.read", "email.send": "emails.send"}

TEMPLATE_RULES = [
    (r"invoice", "invoice_automation"),
    (r"\blead|enquir|inquir|crm", "lead_automation"),
    (r"\bmis\b|daily report|monthly report|sales report|management report", "daily_mis"),
    (r"download .*report|portal|every morning", "portal_report_download"),
    (r"resume|candidate|recruit", "resume_processing"),
    (r"bank statement|reconcil", "bank_statement"),
    (r"\bcsv\b|data entry", "csv_import"),
    (r"\bapi\b|order sync", "api_order_sync"),
]

TOOLS = {
    "find_duplicate_invoices": {"permission": "documents.read", "write": False},
    "pending_emails": {"permission": "emails.read", "write": False},
    "workflow_status": {"permission": "executions.read", "write": False},
    "process_documents": {"permission": "documents.write", "write": True},
    "generate_report": {"permission": "reports.read", "write": True},
    "create_workflow": {"permission": "workflows.write", "write": True},
    "run_workflow": {"permission": "workflows.execute", "write": True},
}


class MessageIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class ConfirmIn(BaseModel):
    tool: str
    args: dict = {}


def _plan_template(db: Session, p: Principal, key: str, text: str) -> dict:
    t = TEMPLATES_BY_KEY[key]
    nodes = t["graph"]["nodes"]
    steps = [{"label": n["data"]["label"], "type": n["type"],
              "category": CATALOG_BY_TYPE[n["type"]]["category"]} for n in nodes]
    perms = sorted({NODE_PERMS.get(n["type"], NODE_PERMS.get(n["type"].split(".")[0], "workflows.execute"))
                    for n in nodes} | {"workflows.write"})
    missing, questions = [], []
    types = {n["type"] for n in nodes}
    integ = {i.type for i in db.scalars(select(Integration).where(Integration.org_id == p.org_id,
                                                                  Integration.status == "connected",
                                                                  Integration.deleted_at.is_(None)))}
    if t["trigger_type"] == "email" and "imap" not in integ:
        missing.append("No mailbox connected: emails can be imported as .eml files, or connect an IMAP mailbox "
                       "under Integrations for automatic intake.")
    if "email.send" in types and "smtp" not in integ:
        missing.append("No SMTP integration: report emails will be prepared and approved but not sent until SMTP "
                       "is configured.")
    if types & {"browser.navigate", "browser.login"}:
        questions.append("Which portal URL should the bot open, and which stored credential should it use?")
    if "http.request" in types:
        questions.append("What is the API URL? Its domain must be registered as an Application.")
    cron = t["trigger_config"].get("cron")
    if key == "daily_mis" and re.search(r"month", text, re.I):
        cron = "0 9 1 * *"
    m = re.search(r"(\d{1,2})\s*(am|pm)", text, re.I)
    if cron and m:
        h = int(m.group(1)) % 12 + (12 if m.group(2).lower() == "pm" else 0)
        parts = cron.split()
        parts[0], parts[1] = "0", str(h)
        cron = " ".join(parts)
    gates = [n["data"]["label"] for n in nodes if n["type"] == "approval.request"]
    return {"template_key": key, "name": t["name"], "description": t["description"], "trigger_type": t["trigger_type"],
            "trigger_config": dict(t["trigger_config"], **({"cron": cron} if cron else {})), "steps": steps,
            "required_permissions": perms, "missing_configuration": missing, "questions": questions,
            "approval_gates": gates}


def _llm_route(text: str) -> Optional[dict]:
    if not llm.is_configured():
        return None
    r = llm.complete_json(
        "Map the user's request onto exactly one allowed tool. Allowed tools: " + ", ".join(TOOLS) +
        ". Allowed template keys for create_workflow: " + ", ".join(TEMPLATES_BY_KEY) +
        ". Return JSON {\"tool\": str, \"template_key\": str|null, \"explanation\": str}.",
        f"User request: {text[:1000]}")
    if isinstance(r, dict) and r.get("tool") in TOOLS:
        if r.get("template_key") and r["template_key"] not in TEMPLATES_BY_KEY:
            r["template_key"] = None
        return r
    return None


def route(text: str) -> dict:
    low = text.lower()
    routed = _llm_route(text)
    if routed:
        routed["method"] = "llm"
        return routed
    if re.search(r"duplicate", low):
        return {"tool": "find_duplicate_invoices", "method": "rules"}
    if re.search(r"(read|check|show|list).*(email|mail)|pending request", low):
        return {"tool": "pending_emails", "method": "rules"}
    if re.search(r"(create|build|make|set ?up|automate|automation|bot)", low):
        for pat, key in TEMPLATE_RULES:
            if re.search(pat, low):
                return {"tool": "create_workflow", "template_key": key, "method": "rules"}
        return {"tool": "create_workflow", "template_key": None, "method": "rules"}
    if re.search(r"extract|process|ocr", low) and re.search(r"pdf|document|invoice|upload", low):
        return {"tool": "process_documents", "method": "rules"}
    if re.search(r"(generate|prepare|create).*(report|mis)|report", low):
        return {"tool": "generate_report", "method": "rules", "period": "month" if "month" in low else "day"}
    if re.search(r"status|failed|running|execution", low):
        return {"tool": "workflow_status", "method": "rules"}
    return {"tool": None, "method": "rules"}


# ---------------------------------------------------------------- tools
def tool_find_duplicates(db: Session, p: Principal) -> dict:
    rows = db.execute(select(ExtractedField.value, func.count(func.distinct(ExtractedField.document_id)),
                             func.array_agg(func.distinct(ExtractedField.document_id)))
                      .join(Document, Document.id == ExtractedField.document_id)
                      .where(ExtractedField.org_id == p.org_id, ExtractedField.key == "invoice_number",
                             ExtractedField.value.is_not(None), Document.deleted_at.is_(None))
                      .group_by(ExtractedField.value).having(func.count(func.distinct(ExtractedField.document_id)) > 1)).all()
    groups = []
    for inv, n, ids in rows:
        docs = db.scalars(select(Document).where(Document.id.in_(ids))).all()
        groups.append({"invoice_number": inv, "count": n,
                       "documents": [{"id": d.id, "filename": d.filename} for d in docs]})
    hashes = db.execute(select(Document.sha256, func.count()).where(Document.org_id == p.org_id,
                                                                    Document.deleted_at.is_(None))
                        .group_by(Document.sha256).having(func.count() > 1)).all()
    return {"duplicate_invoice_numbers": groups, "identical_files": len(hashes),
            "summary": f"Found {len(groups)} invoice number(s) appearing in more than one document and "
                       f"{len(hashes)} identical file upload(s)."}


def tool_pending_emails(db: Session, p: Principal) -> dict:
    start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    rows = db.scalars(select(Email).where(Email.org_id == p.org_id, Email.status == "new")
                      .order_by(Email.is_urgent.desc(), Email.received_at.desc()).limit(50)).all()
    today = [e for e in rows if e.received_at >= start]
    by_intent = {}
    for e in rows:
        by_intent[e.intent or "general"] = by_intent.get(e.intent or "general", 0) + 1
    return {"pending": [{"id": e.id, "from": e.from_addr, "subject": e.subject, "intent": e.intent,
                         "urgent": e.is_urgent, "received_at": e.received_at.isoformat()} for e in rows[:20]],
            "by_intent": by_intent,
            "summary": f"{len(rows)} unprocessed email(s), {len(today)} received today, "
                       f"{sum(1 for e in rows if e.is_urgent)} marked urgent."}


def tool_workflow_status(db: Session, p: Principal) -> dict:
    since = datetime.now(timezone.utc) - timedelta(days=1)
    rows = db.execute(select(WorkflowExecution.status, func.count()).where(
        WorkflowExecution.org_id == p.org_id, WorkflowExecution.created_at >= since).group_by(WorkflowExecution.status)).all()
    failed = db.scalars(select(WorkflowExecution).where(WorkflowExecution.org_id == p.org_id,
                                                        WorkflowExecution.status == "failed")
                        .order_by(WorkflowExecution.created_at.desc()).limit(5)).all()
    return {"last_24h": dict(rows), "recent_failures": [
        {"id": x.id, "workflow": x.workflow.name if x.workflow else None, "error": x.error,
         "suggestion": suggest_fix(x.error or "")} for x in failed],
        "summary": "Executions in the last 24 hours: " + (", ".join(f"{k} {v}" for k, v in rows) or "none")}


def suggest_fix(error: str) -> str:
    e = error.lower()
    if "allow-listed" in e:
        return "Register the target domain as an Application under Integrations."
    if "approval policy" in e:
        return "Add a 'Request human approval' step before this action, or adjust the policy in Settings."
    if "no documents" in e or "attachment" in e:
        return "The email had no supported attachment. Check the sender or the extension filter."
    if "smtp" in e:
        return "Configure and test an SMTP integration."
    if "llm" in e:
        return "Configure an LLM provider (LLM_PROVIDER, LLM_MODEL, LLM_API_KEY) or use rules-based nodes."
    if "timed out" in e:
        return "Increase the node timeout or check the target system's availability."
    if "not permitted" in e:
        return "Grant the action in the digital employee's permission configuration."
    return "Open the execution log for the failing step and correct its configuration."


def tool_process_documents(db: Session, p: Principal) -> dict:
    from app.services.documents import process_document
    docs = db.scalars(select(Document).where(Document.org_id == p.org_id, Document.status == "uploaded",
                                             Document.deleted_at.is_(None)).limit(25)).all()
    done, failed = [], []
    for d in docs:
        try:
            process_document(db, d)
            db.commit()
            done.append({"id": d.id, "filename": d.filename, "doc_type": d.doc_type})
        except Exception as e:  # noqa
            db.commit()
            failed.append({"id": d.id, "filename": d.filename, "error": str(e)})
    invoices = db.scalars(select(Document).where(Document.org_id == p.org_id, Document.doc_type == "invoice",
                                                 Document.deleted_at.is_(None)).order_by(Document.created_at.desc()).limit(50)).all()
    from app.services.documents import field_map
    return {"processed": done, "failed": failed,
            "invoices": [{"id": d.id, "filename": d.filename, **{k: v for k, v in field_map(d).items()
                                                                 if k in ("invoice_number", "invoice_date",
                                                                          "vendor_name", "vendor_gstin",
                                                                          "total_amount")}} for d in invoices],
            "summary": f"Processed {len(done)} pending document(s) ({len(failed)} failed). "
                       f"{len(invoices)} invoice(s) with extracted data listed."}


def tool_generate_report(db: Session, p: Principal, period: str = "month") -> dict:
    from app.engine.handlers import build_xlsx
    from app.models import Report
    from app.services import storage
    import uuid
    now = datetime.now(timezone.utc)
    since = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0) if period == "month" else now - timedelta(days=1)
    invs = db.scalars(select(VendorInvoice).where(VendorInvoice.org_id == p.org_id, VendorInvoice.created_at >= since)).all()
    lds = db.scalars(select(Lead).where(Lead.org_id == p.org_id, Lead.created_at >= since)).all()
    rows = [{"type": "lead", "name": l.name, "company": l.company, "status": l.status, "score": l.score,
             "created": l.created_at.strftime("%Y-%m-%d")} for l in lds]
    summary = {"Period from": since.strftime("%Y-%m-%d"), "Leads": len(lds),
               "Leads won": sum(1 for l in lds if l.status == "won"),
               "Purchase invoices posted": len(invs),
               "Purchase value (INR)": float(sum(float(v.total_amount or 0) for v in invs))}
    name = "Monthly Sales Report" if period == "month" else "Daily Sales Report"
    data = build_xlsx(name, rows, ["type", "name", "company", "status", "score", "created"], summary)
    fn = name.replace(" ", "_") + now.strftime("_%Y%m%d_%H%M") + ".xlsx"
    key = f"{p.org_id}/reports/{uuid.uuid4()}/{fn}"
    storage.put(key, data)
    r = Report(org_id=p.org_id, name=name, kind="sales", storage_key=key, filename=fn, summary=summary)
    db.add(r)
    db.commit()
    return {"report_id": r.id, "filename": fn, "summary_data": summary,
            "summary": f"{name} generated with {len(lds)} lead(s) and {len(invs)} invoice(s)."}


def tool_create_workflow(db: Session, p: Principal, plan: dict) -> dict:
    from app.api.workforce import from_template, FromTemplateIn
    req = type("R", (), {"client": None})()
    out = from_template(FromTemplateIn(template_key=plan["template_key"], name=plan.get("name")), req, p, db)
    wf = db.get(Workflow, out["id"])
    if plan.get("trigger_config"):
        wf.trigger_config = plan["trigger_config"]
        db.commit()
    return {"workflow_id": wf.id, "name": wf.name, "status": wf.status,
            "summary": f"Workflow '{wf.name}' created as a draft. Review it in the builder, then activate it."}


def tool_run_workflow(db: Session, p: Principal, workflow_id: str) -> dict:
    from app.engine.triggers import start_execution
    from app.core.deps import get_owned
    wf = get_owned(db, Workflow, workflow_id, p.org_id)
    ex = start_execution(db, wf, "manual", {}, p.user_id, p.name, enforce_status=False)
    db.refresh(ex)
    return {"execution_id": ex.id, "status": ex.status, "error": ex.error,
            "summary": f"Execution {ex.status}." + (f" Error: {ex.error}. Suggestion: {suggest_fix(ex.error)}" if ex.error else "")}


def _save(db, p, role, content, data=None):
    db.add(CopilotMessage(org_id=p.org_id, user_id=p.user_id, role=role, content=content, data=data or {}))


@router.get("/messages")
def history(p: Principal = Depends(require("copilot.use")), db: Session = Depends(get_db)):
    rows = db.scalars(select(CopilotMessage).where(CopilotMessage.org_id == p.org_id,
                                                   CopilotMessage.user_id == p.user_id)
                      .order_by(CopilotMessage.created_at.desc()).limit(40)).all()
    return [{"id": m.id, "role": m.role, "content": m.content, "data": m.data, "created_at": m.created_at}
            for m in reversed(rows)]


@router.post("/messages")
def chat(data: MessageIn, request: Request, p: Principal = Depends(require("copilot.use")),
         db: Session = Depends(get_db)):
    text = data.message.strip()
    _save(db, p, "user", text)
    r = route(text)
    tool = r.get("tool")
    resp: dict = {"tool": tool, "method": r.get("method"), "llm": llm.provider_info()}
    if tool is None:
        content = ("I can create automations from templates (invoices, leads, MIS reports, resumes, bank statements, "
                   "CSV data entry, API sync, portal downloads), find duplicate invoices, review pending emails, "
                   "process uploaded documents, generate sales reports, and explain failed runs. Try: "
                   "\"Create a bot that processes all incoming purchase invoices\".")
    elif not p.can(TOOLS[tool]["permission"]):
        content = f"You don't have the permission '{TOOLS[tool]['permission']}' required for this request."
        resp["denied"] = True
    elif tool == "create_workflow":
        if not r.get("template_key"):
            content = "Which process should I automate? I have templates for: " + \
                      ", ".join(t["name"] for t in TEMPLATES_BY_KEY.values()) + "."
        else:
            plan = _plan_template(db, p, r["template_key"], text)
            resp["proposal"] = {"tool": "create_workflow", "args": {"plan": plan}}
            content = (f"Here's a proposed workflow: **{plan['name']}** ({len(plan['steps'])} steps, "
                       f"{plan['trigger_type']} trigger). It needs: {', '.join(plan['required_permissions'])}."
                       + (" Human approval gates: " + ", ".join(plan["approval_gates"]) + "." if plan["approval_gates"] else "")
                       + " Confirm to create it as a draft.")
    elif TOOLS[tool]["write"]:
        args = {"period": r.get("period", "month")} if tool == "generate_report" else {}
        resp["proposal"] = {"tool": tool, "args": args}
        content = {"process_documents": "I'll run OCR and extraction on all uploaded documents that haven't been "
                                        "processed yet, then list the invoice data. Confirm to proceed.",
                   "generate_report": f"I'll generate the {'monthly' if args.get('period') == 'month' else 'daily'} "
                                      "sales report as an Excel file from your CRM and ledger. Confirm to proceed.",
                   "run_workflow": "Confirm to run the workflow."}.get(tool, "Confirm to proceed.")
    else:
        result = {"find_duplicate_invoices": tool_find_duplicates, "pending_emails": tool_pending_emails,
                  "workflow_status": tool_workflow_status}[tool](db, p)
        resp["result"] = result
        content = result["summary"]
        audit_p(db, p, "copilot.tool", "copilot", None, {"tool": tool, "write": False}, request)
    resp["content"] = content
    _save(db, p, "assistant", content, resp)
    db.commit()
    return resp


@router.post("/confirm")
def confirm(data: ConfirmIn, request: Request, p: Principal = Depends(require("copilot.use")),
            db: Session = Depends(get_db)):
    spec = TOOLS.get(data.tool)
    if not spec or not spec["write"]:
        raise HTTPException(400, "Unknown or non-confirmable tool")
    if not p.can(spec["permission"]):
        raise HTTPException(403, f"Missing permission: {spec['permission']}")
    if data.tool == "create_workflow":
        plan = data.args.get("plan") or {}
        if plan.get("template_key") not in TEMPLATES_BY_KEY:
            raise HTTPException(422, "Invalid plan")
        result = tool_create_workflow(db, p, plan)
    elif data.tool == "process_documents":
        result = tool_process_documents(db, p)
    elif data.tool == "generate_report":
        result = tool_generate_report(db, p, "month" if data.args.get("period") != "day" else "day")
    else:
        result = tool_run_workflow(db, p, str(data.args.get("workflow_id")))
    audit_p(db, p, "copilot.tool", "copilot", None, {"tool": data.tool, "write": True, "confirmed": True}, request)
    _save(db, p, "assistant", result["summary"], {"tool": data.tool, "result": result})
    db.commit()
    return {"tool": data.tool, "result": result, "content": result["summary"]}
