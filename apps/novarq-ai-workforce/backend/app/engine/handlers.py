"""Node handlers. Each handler(ctx, config) -> dict output. Config arrives with templates already resolved."""
import csv
import io
import json
import re
import time
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlparse

import httpx
from sqlalchemy import select, func

from app.core.crypto import decrypt_str
from app.engine.executor import NodeContext, WaitForApproval, PolicyViolation
from app.models import (Email, Document, OutboundEmail, VendorInvoice, Lead, User, Department, AutomationTask,
                        Approval, Report, Integration, Credential, Application, WorkflowExecution, Organisation,
                        OcrResult)
from app.services import storage, llm
from app.services.audit import audit, notify
from app.services.documents import (process_document, field_map, find_invoice_duplicates, apply_validation,
                                    store_document, add_event)
from app.services.email_service import classify_email, draft_reply, poll_mailbox, send_outbound
from app.services.extraction import extract_lead, parse_amount, EMAIL_RE, extract_generic_kv
from app.services.gstin import validate_gstin

HANDLERS: dict = {}


def handler(name):
    def deco(fn):
        HANDLERS[name] = fn
        return fn
    return deco


def _as_list(v) -> list:
    if v is None or v == "":
        return []
    if isinstance(v, list):
        return v
    if isinstance(v, str) and v.startswith("["):
        try:
            return json.loads(v)
        except json.JSONDecodeError:
            pass
    if isinstance(v, str) and "," in v:
        return [x.strip() for x in v.split(",") if x.strip()]
    return [v]


def _bool(v) -> bool:
    return v in (True, "true", "True", 1, "1", "yes")


def _owned(ctx: NodeContext, model, obj_id):
    if not obj_id:
        raise ValueError(f"{model.__name__} id is required")
    obj = ctx.db.get(model, str(obj_id))
    if obj is None or obj.org_id != ctx.org_id:
        raise ValueError(f"{model.__name__} {obj_id} not found in this organisation")
    return obj


def email_dict(e: Email) -> dict:
    return {"id": e.id, "from": e.from_addr, "from_name": e.from_name, "subject": e.subject,
            "body": e.body_text[:5000], "received_at": e.received_at.isoformat(), "intent": e.intent,
            "is_urgent": e.is_urgent, "category": e.category, "attachments": e.attachments}


# ---------------------------------------------------------------- trigger
@handler("trigger.start")
def h_trigger(ctx: NodeContext, cfg):
    return dict(ctx.execution.trigger_payload or {}, trigger_type=ctx.execution.trigger_type)


# ---------------------------------------------------------------- email
@handler("email.read")
def h_email_read(ctx: NodeContext, cfg):
    ctx.employee_allows("email.read")
    trig = ctx.execution.trigger_payload or {}
    if cfg.get("source", "trigger") == "trigger" and trig.get("email_id"):
        e = _owned(ctx, Email, trig["email_id"])
        return {"email": email_dict(e), "emails": [email_dict(e)], "count": 1}
    if cfg.get("integration_id"):
        integ = _owned(ctx, Integration, cfg["integration_id"])
        new = poll_mailbox(ctx.db, integ)
        ctx.log(f"Synced mailbox {integ.name}: {len(new)} new email(s)")
    q = select(Email).where(Email.org_id == ctx.org_id)
    if cfg.get("intent"):
        q = q.where(Email.intent == cfg["intent"])
    if _bool(cfg.get("only_new", True)):
        q = q.where(Email.status == "new")
    hours = float(cfg.get("since_hours") or 0)
    if hours:
        q = q.where(Email.received_at >= datetime.now(timezone.utc) - timedelta(hours=hours))
    rows = ctx.db.scalars(q.order_by(Email.received_at.desc()).limit(int(cfg.get("limit") or 20))).all()
    emails = [email_dict(e) for e in rows]
    return {"emails": emails, "email": emails[0] if emails else None, "count": len(emails)}


@handler("email.download_attachment")
def h_attachments(ctx: NodeContext, cfg):
    e = _owned(ctx, Email, cfg.get("email_id"))
    exts = {x.strip().lower() for x in str(cfg.get("extensions") or "").split(",") if x.strip()}
    ids, files = [], []
    for a in e.attachments or []:
        fn = a.get("filename", "")
        if exts and "." + fn.rsplit(".", 1)[-1].lower() not in exts:
            continue
        if a.get("document_id"):
            ids.append(a["document_id"])
            files.append(fn)
    ctx.log(f"{len(ids)} attachment(s) available as documents")
    return {"document_ids": ids, "document_id": ids[0] if ids else None, "filenames": files, "count": len(ids)}


@handler("email.classify")
def h_email_classify(ctx: NodeContext, cfg):
    e = _owned(ctx, Email, cfg.get("email_id"))
    c = classify_email(e.subject, e.body_text, [a.get("filename", "") for a in e.attachments or []])
    c["method"] = "rules"
    if _bool(cfg.get("use_llm")) and llm.is_configured():
        r = llm.complete_json("Classify the email. Return JSON {\"intent\": one of [invoice, purchase_order, "
                              "sales_enquiry, support, payment, hr, general], \"is_urgent\": bool}.",
                              llm.wrap_untrusted(f"Subject: {e.subject}\n\n{e.body_text}"))
        if r and r.get("intent") in ("invoice", "purchase_order", "sales_enquiry", "support", "payment", "hr", "general"):
            c.update(intent=r["intent"], is_urgent=bool(r.get("is_urgent")), method="llm")
    e.intent, e.is_urgent, e.category = c["intent"], c["is_urgent"], c["category"]
    return c


@handler("email.draft_reply")
def h_draft(ctx: NodeContext, cfg):
    src = _owned(ctx, Email, cfg["email_id"]) if cfg.get("email_id") else None
    to = _as_list(cfg.get("to")) or ([src.from_addr] if src else [])
    to = [t for t in to if EMAIL_RE.fullmatch(str(t))]
    if not to:
        raise ValueError("Draft needs at least one valid recipient")
    subject = cfg.get("subject") or (f"Re: {src.subject}" if src else "Message")
    body = cfg.get("body") or (draft_reply(src) if src else "")
    atts = []
    if cfg.get("attach_report_id"):
        rep = _owned(ctx, Report, cfg["attach_report_id"])
        atts.append({"storage_key": rep.storage_key, "filename": rep.filename})
    out = OutboundEmail(org_id=ctx.org_id, to_addrs=to, subject=subject, body=body, attachments=atts,
                        in_reply_to_email_id=src.id if src else None, execution_id=ctx.execution.id)
    ctx.db.add(out)
    if src:
        src.draft_reply = body
    ctx.db.flush()
    return {"outbound_id": out.id, "to": to, "subject": subject, "body": body}


@handler("email.send")
def h_send(ctx: NodeContext, cfg):
    ctx.employee_allows("email.send")
    ctx.check_policy("email.send")
    out = _owned(ctx, OutboundEmail, cfg.get("outbound_id"))
    if out.status == "draft":
        out.status = "approved"
    try:
        files = [(a["filename"], storage.get(a["storage_key"])) for a in out.attachments or []]
        send_outbound(ctx.db, out, files)
        audit(ctx.db, ctx.org_id, "email.sent", actor_type="bot", actor_name=ctx.workflow.name,
              entity_type="outbound_email", entity_id=out.id, details={"to": out.to_addrs})
        return {"sent": True, "outbound_id": out.id}
    except RuntimeError as e:
        out.error = str(e)
        ctx.log(f"Not sent: {e}", level="warn")
        if _bool(cfg.get("fail_if_unsent")):
            raise
        return {"sent": False, "reason": str(e), "outbound_id": out.id}


# ---------------------------------------------------------------- documents
def _doc_summary(doc: Document, db) -> dict:
    ocr = db.scalar(select(OcrResult).where(OcrResult.document_id == doc.id))
    return {"document_id": doc.id, "filename": doc.filename, "doc_type": doc.doc_type, "pages": doc.page_count,
            "ocr_engine": ocr.engine if ocr else None, "avg_confidence": ocr.avg_confidence if ocr else None,
            "fields": field_map(doc),
            "low_confidence_fields": [f.key for f in doc.fields if f.value and f.confidence < 0.8]}


@handler("document.ocr")
def h_ocr(ctx: NodeContext, cfg):
    ctx.employee_allows("document.ocr")
    ids = _as_list(cfg.get("document_ids") or cfg.get("document_id"))
    if not ids:
        raise ValueError("No documents to process")
    results = []
    for i in ids:
        doc = _owned(ctx, Document, i)
        process_document(ctx.db, doc, force_type=cfg.get("force_type") or None)
        results.append(_doc_summary(doc, ctx.db))
        ctx.log(f"OCR {doc.filename}: type={doc.doc_type}, engine={results[-1]['ocr_engine']}")
    first = results[0]
    return {"documents": results, "document_id": first["document_id"], "fields": first["fields"],
            "doc_type": first["doc_type"], "count": len(results)}


@handler("document.read_pdf")
def h_read_pdf(ctx, cfg):
    doc = _owned(ctx, Document, cfg.get("document_id"))
    if not doc.filename.lower().endswith(".pdf"):
        raise ValueError("Document is not a PDF")
    return h_extract_text(ctx, cfg)


@handler("document.extract_text")
def h_extract_text(ctx: NodeContext, cfg):
    doc = _owned(ctx, Document, cfg.get("document_id"))
    ocr = ctx.db.scalar(select(OcrResult).where(OcrResult.document_id == doc.id))
    if not ocr:
        process_document(ctx.db, doc)
        ocr = ctx.db.scalar(select(OcrResult).where(OcrResult.document_id == doc.id))
    return {"document_id": doc.id, "text": ocr.full_text, "pages": doc.page_count, "engine": ocr.engine,
            "tables": ocr.tables[:5]}


@handler("document.extract_data")
def h_extract_data(ctx: NodeContext, cfg):
    schema = cfg.get("schema") or "invoice"
    text = cfg.get("text")
    doc = None
    if cfg.get("document_id"):
        doc = _owned(ctx, Document, cfg["document_id"])
        if doc.status not in ("processed", "reviewed"):
            process_document(ctx.db, doc, force_type="invoice" if schema == "invoice" else None)
        ocr = ctx.db.scalar(select(OcrResult).where(OcrResult.document_id == doc.id))
        text = ocr.full_text if ocr else ""
    if schema == "invoice":
        if not doc:
            raise ValueError("Invoice extraction needs a document")
        fields = field_map(doc)
        conf = {f.key: f.confidence for f in doc.fields}
        out = {"fields": fields, "confidence": conf, "document_id": doc.id, "method": "rules"}
    elif schema == "lead":
        trig = ctx.execution.trigger_payload or {}
        em = ctx.db.get(Email, trig["email_id"]) if trig.get("email_id") else None
        fields = extract_lead(text or (em.body_text if em else ""), em.from_addr if em else "",
                              em.from_name if em else "")
        out = {"fields": fields, "method": "rules"}
    else:
        out = {"fields": {x["key"]: x["value"] for x in extract_generic_kv(text or "")}, "method": "rules"}
    if _bool(cfg.get("use_llm")) and llm.is_configured() and text:
        keys = list(out["fields"].keys())
        r = llm.complete_json(f"Extract these fields as JSON object with exactly these keys: {keys}. Use null when "
                              "a value is absent.", llm.wrap_untrusted(text))
        if isinstance(r, dict):
            for k in keys:
                if r.get(k) not in (None, "") and not out["fields"].get(k):
                    out["fields"][k] = str(r[k])
            out["method"] = "rules+llm"
    return out


@handler("document.duplicate_check")
def h_dup(ctx: NodeContext, cfg):
    doc = _owned(ctx, Document, cfg.get("document_id"))
    dups = find_invoice_duplicates(ctx.db, doc)
    return {"is_duplicate": bool(dups), "duplicates": dups, "_branch": "duplicate" if dups else "unique"}


@handler("data.validate")
def h_validate(ctx: NodeContext, cfg):
    data = cfg.get("data") or {}
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except json.JSONDecodeError:
            data = {}
    rules = cfg.get("rules") or []
    if isinstance(rules, str):
        rules = json.loads(rules or "[]")
    preset = cfg.get("preset")
    if preset == "invoice":
        rules = [{"field": "invoice_number", "rule": "required"}, {"field": "invoice_date", "rule": "required"},
                 {"field": "vendor_gstin", "rule": "gstin"}, {"field": "total_amount", "rule": "positive"},
                 {"field": "total_amount", "rule": "totals_match"}] + rules
    elif preset == "lead":
        rules = [{"field": "email", "rule": "email"}, {"field": "name", "rule": "required"}] + rules
    errors, checks = [], []
    for r in rules:
        f, rule = r.get("field"), r.get("rule")
        v = data.get(f) if isinstance(data, dict) else None
        ok, msg = True, "ok"
        if rule == "required":
            ok, msg = v not in (None, ""), f"{f} is required"
        elif rule == "gstin":
            ok, msg = validate_gstin(v)
        elif rule == "positive":
            a = parse_amount(v)
            ok, msg = a is not None and a > 0, f"{f} must be a positive amount"
        elif rule == "email":
            ok, msg = bool(v and EMAIL_RE.fullmatch(str(v))), f"{f} must be a valid email"
        elif rule == "phone":
            ok, msg = bool(v and len(re.sub(r"\D", "", str(v))) >= 10), f"{f} must be a valid phone"
        elif rule == "regex":
            ok, msg = bool(v and re.fullmatch(r.get("value", ".*"), str(v))), f"{f} format invalid"
        elif rule == "max":
            a = parse_amount(v)
            ok, msg = a is not None and a <= float(r.get("value")), f"{f} exceeds {r.get('value')}"
        elif rule == "totals_match":
            total, sub = parse_amount(data.get("total_amount")), parse_amount(data.get("subtotal"))
            tax = sum(x for x in (parse_amount(data.get(k)) for k in ("cgst", "sgst", "igst")) if x)
            if total is not None and sub is not None:
                ok = abs(sub + tax - total) <= max(1.0, total * 0.005)
                msg = f"taxable {sub} + tax {tax} != total {total}"
        checks.append({"field": f, "rule": rule, "ok": ok, "message": "ok" if ok else msg})
        if not ok:
            errors.append(msg)
    summary = f"all {len(checks)} checks passed" if not errors else "; ".join(str(e) for e in errors)
    return {"valid": not errors, "errors": errors, "checks": checks, "summary": summary,
            "_branch": "valid" if not errors else "invalid"}


# ---------------------------------------------------------------- spreadsheets
def _doc_bytes(ctx, doc_id):
    doc = _owned(ctx, Document, doc_id)
    return doc, storage.get(doc.storage_key)


def _rows_to_dicts(rows: list[list]) -> list[dict]:
    if not rows:
        return []
    header = [str(h or f"col{i + 1}").strip() for i, h in enumerate(rows[0])]
    return [{header[i]: (r[i] if i < len(r) else None) for i in range(len(header))} for r in rows[1:]]


@handler("excel.read")
def h_excel_read(ctx, cfg):
    import openpyxl
    doc, data = _doc_bytes(ctx, cfg.get("document_id"))
    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    ws = wb[cfg["sheet"]] if cfg.get("sheet") else wb.worksheets[0]
    rows = [list(r) for r in ws.iter_rows(values_only=True) if any(c is not None for c in r)]
    out = _rows_to_dicts(rows)
    return {"rows": json.loads(json.dumps(out, default=str)), "count": len(out), "sheet": ws.title}


@handler("csv.read")
def h_csv_read(ctx, cfg):
    doc, data = _doc_bytes(ctx, cfg.get("document_id"))
    rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig", errors="replace"))))
    out = _rows_to_dicts(rows)
    return {"rows": out, "count": len(out)}


def build_xlsx(name: str, rows: list[dict], columns: list[str] | None, summary: Any) -> bytes:
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Data"
    cols = columns or (list(rows[0].keys()) if rows else [])
    ws.append(cols)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="0B1B3F")
    for r in rows:
        ws.append([r.get(c) if not isinstance(r.get(c), (dict, list)) else json.dumps(r.get(c)) for c in cols])
    for i, c in enumerate(cols, start=1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = max(12, min(40, len(c) + 4))
    if summary:
        s = wb.create_sheet("Summary", 0)
        s.append([name])
        s["A1"].font = Font(bold=True, size=14)
        s.append([f"Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} by NOVARQ"])
        s.append([])
        if isinstance(summary, dict):
            for k, v in summary.items():
                if isinstance(v, list):
                    s.append([k])
                    if v and isinstance(v[0], dict):
                        s.append(list(v[0].keys()))
                        for row in v:
                            s.append(list(row.values()))
                    s.append([])
                else:
                    s.append([k, v if not isinstance(v, dict) else json.dumps(v)])
        s.column_dimensions["A"].width = 32
        s.column_dimensions["B"].width = 20
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@handler("excel.write")
def h_excel_write(ctx: NodeContext, cfg):
    rows = cfg.get("rows") or []
    if isinstance(rows, str):
        rows = json.loads(rows)
    cols = _as_list(cfg.get("columns")) or None
    name = cfg.get("name") or "Report"
    data = build_xlsx(name, rows, cols, cfg.get("summary"))
    fn = re.sub(r"[^\w.-]+", "_", name) + f"_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    key = f"{ctx.org_id}/reports/{uuid.uuid4()}/{fn}"
    storage.put(key, data)
    summ = cfg.get("summary") if isinstance(cfg.get("summary"), dict) else {}
    rep = Report(org_id=ctx.org_id, name=name, storage_key=key, filename=fn, execution_id=ctx.execution.id,
                 summary=json.loads(json.dumps({k: v for k, v in summ.items() if not isinstance(v, list)}, default=str)))
    ctx.db.add(rep)
    ctx.db.flush()
    return {"report_id": rep.id, "filename": fn, "rows": len(rows), "size_bytes": len(data)}


# ---------------------------------------------------------------- data
DATASETS = {
    "vendor_invoices": (VendorInvoice, ["invoice_number", "invoice_date", "vendor_name", "vendor_gstin",
                                        "subtotal", "tax_amount", "total_amount", "status", "confirmation_ref",
                                        "created_at"]),
    "leads": (Lead, ["name", "email", "phone", "company", "requirement", "status", "score", "source", "created_at"]),
    "documents": (Document, ["filename", "doc_type", "status", "source", "page_count", "created_at"]),
    "executions": (WorkflowExecution, ["workflow_id", "status", "trigger_type", "duration_ms", "error", "created_at"]),
    "emails": (Email, ["from_addr", "subject", "intent", "category", "is_urgent", "status", "received_at"]),
    "tasks": (AutomationTask, ["title", "status", "priority", "due_at", "completed_at", "created_at"]),
}


@handler("db.query")
def h_db_query(ctx: NodeContext, cfg):
    ds = cfg.get("dataset")
    if ds not in DATASETS:
        raise ValueError(f"Dataset {ds!r} is not allow-listed")
    model, cols = DATASETS[ds]
    q = select(model).where(model.org_id == ctx.org_id)
    days = float(cfg.get("since_days") or 0)
    if days:
        q = q.where(model.created_at >= datetime.now(timezone.utc) - timedelta(days=days))
    rows = ctx.db.scalars(q.order_by(model.created_at.desc()).limit(int(cfg.get("limit") or 500))).all()
    out = []
    for r in rows:
        d = {}
        for c in cols:
            v = getattr(r, c)
            d[c] = v.isoformat() if isinstance(v, datetime) else (float(v) if hasattr(v, "as_tuple") else v)
        if ds == "executions":
            wf = r.workflow
            d["workflow"] = wf.name if wf else None
        out.append(d)
    return {"rows": out, "count": len(out), "dataset": ds}


@handler("data.aggregate")
def h_aggregate(ctx, cfg):
    rows = cfg.get("rows") or []
    if isinstance(rows, str):
        rows = json.loads(rows)
    gb = cfg.get("group_by")
    sums = _as_list(cfg.get("sum_fields"))
    groups = defaultdict(lambda: {"count": 0, **{f"sum_{s}": 0.0 for s in sums}})
    totals = {"count": 0, **{f"sum_{s}": 0.0 for s in sums}}
    for r in rows:
        g = str(r.get(gb)) if gb else "all"
        groups[g]["count"] += 1
        totals["count"] += 1
        for s in sums:
            v = parse_amount(r.get(s)) or 0.0
            groups[g][f"sum_{s}"] = round(groups[g][f"sum_{s}"] + v, 2)
            totals[f"sum_{s}"] = round(totals[f"sum_{s}"] + v, 2)
    by_group = [{gb or "group": k, **v} for k, v in sorted(groups.items())]
    return {"totals": totals, "groups": by_group, "summary": {**totals, "breakdown": by_group}}


@handler("db.update")
def h_db_update(ctx: NodeContext, cfg):
    action = cfg.get("action")
    p = cfg.get("params") or {}
    if isinstance(p, str):
        p = json.loads(p)
    ctx.employee_allows(f"db.{action}")
    if action == "post_vendor_invoice":
        f = p.get("fields") or p
        total = parse_amount(f.get("total_amount"))
        ctx.check_policy("db.post_invoice", total)
        inv_no = f.get("invoice_number")
        if not inv_no:
            raise ValueError("invoice_number is required to post an invoice")
        exists = ctx.db.scalar(select(VendorInvoice).where(VendorInvoice.org_id == ctx.org_id,
                                                           VendorInvoice.invoice_number == inv_no,
                                                           VendorInvoice.vendor_gstin == f.get("vendor_gstin"),
                                                           VendorInvoice.status == "posted"))
        if exists:
            raise ValueError(f"Invoice {inv_no} is already posted ({exists.confirmation_ref})")
        ref = "AP-" + datetime.now().strftime("%y%m%d") + "-" + uuid.uuid4().hex[:6].upper()
        vi = VendorInvoice(org_id=ctx.org_id, document_id=p.get("document_id"), execution_id=ctx.execution.id,
                           invoice_number=inv_no, invoice_date=f.get("invoice_date"), vendor_name=f.get("vendor_name"),
                           vendor_gstin=f.get("vendor_gstin"), buyer_gstin=f.get("buyer_gstin"),
                           subtotal=parse_amount(f.get("subtotal")), tax_amount=parse_amount(f.get("tax_amount")),
                           total_amount=total, confirmation_ref=ref)
        ctx.db.add(vi)
        if p.get("document_id"):
            d = ctx.db.get(Document, p["document_id"])
            if d and d.org_id == ctx.org_id:
                add_event(ctx.db, d, "posted_to_accounts", {"confirmation_ref": ref})
        ctx.db.flush()
        audit(ctx.db, ctx.org_id, "accounts.invoice_posted", actor_type="bot", actor_name=ctx.workflow.name,
              entity_type="vendor_invoice", entity_id=vi.id, details={"invoice_number": inv_no, "total": total})
        from app.engine.triggers import emit_event
        emit_event(ctx.db, ctx.org_id, "invoice.posted", {"vendor_invoice_id": vi.id})
        return {"vendor_invoice_id": vi.id, "confirmation_ref": ref, "total_amount": total}
    if action == "update_lead_status":
        lead = _owned(ctx, Lead, p.get("lead_id"))
        lead.status = p.get("status", lead.status)
        return {"lead_id": lead.id, "status": lead.status}
    if action == "mark_email_processed":
        e = _owned(ctx, Email, p.get("email_id"))
        e.status = "processed"
        return {"email_id": e.id, "status": "processed"}
    raise ValueError(f"Action {action!r} is not allow-listed")


# ---------------------------------------------------------------- CRM / tasks
@handler("crm.create_lead")
def h_lead(ctx: NodeContext, cfg):
    d = cfg.get("data") or {}
    if not d.get("email") and not d.get("phone"):
        raise ValueError("Lead needs an email or phone")
    existing = ctx.db.scalar(select(Lead).where(Lead.org_id == ctx.org_id, Lead.email == d.get("email"))) \
        if d.get("email") else None
    score = 20 + 20 * bool(d.get("company")) + 20 * bool(d.get("phone")) + 20 * bool(d.get("requirement")) + \
        20 * bool(d.get("quantity"))
    if existing:
        existing.requirement = d.get("requirement") or existing.requirement
        existing.phone = existing.phone or d.get("phone")
        existing.score = max(existing.score, score)
        lead, created = existing, False
    else:
        lead = Lead(org_id=ctx.org_id, name=d.get("name") or (d.get("email") or "Unknown").split("@")[0],
                    email=d.get("email"), phone=d.get("phone"), company=d.get("company"),
                    requirement=(d.get("requirement") or "") + (f" ({d['quantity']})" if d.get("quantity") else ""),
                    source="email" if cfg.get("email_id") else "workflow",
                    source_email_id=cfg.get("email_id") or None, score=score, execution_id=ctx.execution.id)
        ctx.db.add(lead)
        created = True
    ctx.db.flush()
    if created:
        from app.engine.triggers import emit_event
        emit_event(ctx.db, ctx.org_id, "lead.created", {"lead_id": lead.id})
    return {"lead_id": lead.id, "created": created, "score": lead.score, "name": lead.name}


@handler("crm.assign")
def h_assign(ctx: NodeContext, cfg):
    lead = _owned(ctx, Lead, cfg.get("lead_id"))
    dept = ctx.db.scalar(select(Department).where(Department.org_id == ctx.org_id,
                                                  Department.name == (cfg.get("department") or "Sales")))
    q = select(User).where(User.org_id == ctx.org_id, User.is_active.is_(True), User.deleted_at.is_(None))
    if dept:
        q = q.where(User.department_id == dept.id)
    users = ctx.db.scalars(q.order_by(User.created_at)).all()
    if not users:
        raise ValueError(f"No active users in department {cfg.get('department') or 'Sales'} to assign")
    # round robin: fewest open leads first
    counts = {u.id: ctx.db.scalar(select(func.count()).select_from(Lead).where(
        Lead.assigned_to == u.id, Lead.status.in_(["new", "contacted"]))) for u in users}
    chosen = min(users, key=lambda u: (counts[u.id], u.created_at))
    lead.assigned_to = chosen.id
    notify(ctx.db, ctx.org_id, f"New lead assigned: {lead.name}", lead.requirement or "", "/tasks", user_id=chosen.id)
    return {"lead_id": lead.id, "assignee_id": chosen.id, "assignee_name": chosen.full_name,
            "assignee_email": chosen.email}


@handler("task.create")
def h_task(ctx: NodeContext, cfg):
    hours = float(cfg.get("due_in_hours") or 24)
    t = AutomationTask(org_id=ctx.org_id, title=(cfg.get("title") or "Follow up")[:250],
                       description=cfg.get("description"), priority=cfg.get("priority") or "medium",
                       assignee_id=cfg.get("assignee_id") or None, execution_id=ctx.execution.id,
                       digital_employee_id=ctx.execution.digital_employee_id,
                       related_type=cfg.get("related_type"), related_id=cfg.get("related_id"),
                       due_at=datetime.now(timezone.utc) + timedelta(hours=hours))
    if t.assignee_id:
        _owned(ctx, User, t.assignee_id)
    ctx.db.add(t)
    ctx.db.flush()
    return {"task_id": t.id, "title": t.title, "due_at": t.due_at.isoformat()}


# ---------------------------------------------------------------- integrations
def _domain_allowed(ctx: NodeContext, url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    org = ctx.db.get(Organisation, ctx.org_id)
    allowed = set((org.settings or {}).get("allowed_domains", []))
    for app in ctx.db.scalars(select(Application).where(Application.org_id == ctx.org_id,
                                                        Application.deleted_at.is_(None))):
        allowed |= set(app.allowed_domains or [])
        if app.base_url:
            allowed.add((urlparse(app.base_url).hostname or "").lower())
    return any(host == d or host.endswith("." + d) for d in allowed if d)


@handler("http.request")
def h_http(ctx: NodeContext, cfg):
    url = cfg.get("url") or ""
    if urlparse(url).scheme not in ("http", "https"):
        raise ValueError("Only http(s) URLs are allowed")
    if not _domain_allowed(ctx, url):
        raise PolicyViolation(f"Domain of {url} is not allow-listed. Add it under Integrations > Applications.")
    method = (cfg.get("method") or "GET").upper()
    ctx.employee_allows("http.request")
    if method != "GET":
        ctx.check_policy("http.write")
    headers = cfg.get("headers") or {}
    if isinstance(headers, str):
        headers = json.loads(headers or "{}")
    if cfg.get("credential_id"):
        cred = _owned(ctx, Credential, cfg["credential_id"])
        headers["Authorization"] = f"Bearer {decrypt_str(cred.encrypted_secret)}"
        cred.last_used_at = datetime.now(timezone.utc)
    body = cfg.get("body")
    if isinstance(body, str) and body.strip().startswith(("{", "[")):
        body = json.loads(body)
    r = httpx.request(method, url, headers=headers, json=body if method != "GET" and body else None, timeout=30,
                      follow_redirects=False)
    try:
        data = r.json()
    except ValueError:
        data = r.text[:5000]
    if r.status_code >= 500:
        raise RuntimeError(f"HTTP {r.status_code} from {url}")
    return {"status_code": r.status_code, "ok": r.is_success, "data": data}


# ---------------------------------------------------------------- logic
def _cmp(left, op, right) -> bool:
    if op in ("is_empty", "not_empty"):
        empty = left in (None, "", [], {}) or left == "None"
        return empty if op == "is_empty" else not empty
    if op == "is_true":
        return _bool(left)
    if op == "contains":
        return str(right).lower() in (json.dumps(left).lower() if isinstance(left, (list, dict)) else str(left).lower())
    ln, rn = parse_amount(left) if left not in (None, "") else None, parse_amount(right) if right not in (None, "") else None
    numeric = ln is not None and rn is not None and re.fullmatch(r"[-₹,\d.\s]+", str(left)) and re.fullmatch(r"[-₹,\d.\s]+", str(right))
    a, b = (ln, rn) if numeric else (str(left), str(right))
    return {"==": a == b, "!=": a != b, ">": a > b, ">=": a >= b, "<": a < b, "<=": a <= b}[op]


@handler("logic.condition")
def h_condition(ctx, cfg):
    res = _cmp(cfg.get("left"), cfg.get("operator") or "==", cfg.get("right"))
    return {"result": res, "_branch": "true" if res else "false"}


@handler("logic.compare")
def h_compare(ctx, cfg):
    a, b = cfg.get("a"), cfg.get("b")
    na, nb = parse_amount(a), parse_amount(b)
    tol = float(cfg.get("tolerance") or 0)
    if na is not None and nb is not None:
        eq = abs(na - nb) <= tol
        return {"equal": eq, "difference": round(na - nb, 2), "_branch": "equal" if eq else "different"}
    eq = str(a).strip().lower() == str(b).strip().lower()
    return {"equal": eq, "_branch": "equal" if eq else "different"}


@handler("logic.parallel")
def h_parallel(ctx, cfg):
    return {"forked": True}


@handler("logic.join")
def h_join(ctx, cfg):
    return {"joined": True}


@handler("logic.delay")
def h_delay(ctx, cfg):
    s = min(float(cfg.get("seconds") or 1), 60)
    time.sleep(s)
    return {"waited_seconds": s}


@handler("logic.set")
def h_set(ctx, cfg):
    v = cfg.get("values") or {}
    return v if isinstance(v, dict) else {"value": v}


# ---------------------------------------------------------------- AI
@handler("ai.extract")
def h_ai_extract(ctx, cfg):
    if not llm.is_configured():
        raise RuntimeError("No LLM provider configured. Set LLM_PROVIDER / LLM_MODEL / LLM_API_KEY (see README).")
    keys = _as_list(cfg.get("fields"))
    r = llm.complete_json(f"Extract the fields {keys} and return a JSON object with exactly those keys "
                          "(null when absent).", llm.wrap_untrusted(str(cfg.get("text") or "")))
    if not isinstance(r, dict):
        raise RuntimeError("LLM did not return valid JSON")
    return {"fields": {k: (None if r.get(k) is None else str(r.get(k))[:500]) for k in keys}, "method": "llm"}


# ---------------------------------------------------------------- human
@handler("approval.request")
def h_approval(ctx: NodeContext, cfg):
    payload = cfg.get("payload")
    if not isinstance(payload, dict):
        payload = {"data": payload}
    a = Approval(org_id=ctx.org_id, execution_id=ctx.execution.id, node_key=ctx.node_key,
                 title=(cfg.get("title") or f"Approval required: {ctx.workflow.name}")[:250],
                 description=cfg.get("description"), action=cfg.get("action"),
                 payload=json.loads(json.dumps(payload, default=str)),
                 approver_role=cfg.get("approver_role") or "approver")
    ctx.db.add(a)
    ctx.db.flush()
    notify(ctx.db, ctx.org_id, a.title, a.description or "", "/approvals", level="warn")
    audit(ctx.db, ctx.org_id, "approval.requested", actor_type="bot", actor_name=ctx.workflow.name,
          entity_type="approval", entity_id=a.id)
    ctx.db.commit()
    raise WaitForApproval(a.id)


@handler("notify")
def h_notify(ctx, cfg):
    notify(ctx.db, ctx.org_id, cfg.get("title") or "Workflow notification", cfg.get("body") or "",
           f"/executions/{ctx.execution.id}")
    return {"notified": True}


@handler("end.complete")
def h_end(ctx: NodeContext, cfg):
    outs = cfg.get("outputs") or {}
    if isinstance(outs, str):
        outs = {"result": outs}
    ref = "NVQ-" + uuid.uuid4().hex[:8].upper()
    outs = dict(outs, confirmation=ref, message=cfg.get("status_message") or "Workflow completed")
    ctx.execution.outputs = json.loads(json.dumps(outs, default=str))
    return outs


# browser handlers registered from services.browser
from app.services import browser as _browser  # noqa: E402,F401
