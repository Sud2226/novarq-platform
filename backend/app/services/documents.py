import hashlib
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select, delete
from sqlalchemy.orm import Session

from app.models import Document, OcrResult, ExtractedField, DocumentEvent, VendorInvoice
from app.services import storage
from app.services.extraction import (classify, extract_invoice, extract_generic_kv, validate_invoice_fields,
                                    extract_line_items)
from app.services.ocr import run_ocr
from app.services.usage import incr

LOW_CONFIDENCE = 0.80


def store_document(db: Session, org_id: str, filename: str, data: bytes, content_type: str, *, source="upload",
                   user_id=None, email_id=None) -> Document:
    sha = hashlib.sha256(data).hexdigest()
    safe = "".join(c for c in filename if c.isalnum() or c in "._- ")[:200] or "file"
    key = f"{org_id}/documents/{uuid.uuid4()}/{safe}"
    storage.put(key, data)
    dup = db.scalar(select(Document).where(Document.org_id == org_id, Document.sha256 == sha,
                                           Document.deleted_at.is_(None)).order_by(Document.created_at))
    doc = Document(org_id=org_id, filename=safe, content_type=content_type, size_bytes=len(data), sha256=sha,
                   storage_key=key, source=source, uploaded_by=user_id, email_id=email_id,
                   duplicate_of_id=dup.id if dup else None)
    db.add(doc)
    db.flush()
    add_event(db, doc, "uploaded", {"source": source, "size": len(data),
                                    "exact_duplicate_of": dup.id if dup else None}, user_id)
    incr(db, org_id, "documents")
    return doc


def add_event(db: Session, doc: Document, event: str, details: dict, user_id=None):
    db.add(DocumentEvent(org_id=doc.org_id, document_id=doc.id, event=event, details=details, user_id=user_id))


def process_document(db: Session, doc: Document, force_type: Optional[str] = None) -> Document:
    doc.status = "processing"
    db.flush()
    try:
        data = storage.get(doc.storage_key)
        out = run_ocr(data, doc.filename)
    except Exception as e:  # noqa
        doc.status = "failed"
        doc.error = f"OCR failed: {e}"
        add_event(db, doc, "processing_failed", {"error": str(e)})
        db.flush()
        raise
    db.execute(delete(OcrResult).where(OcrResult.document_id == doc.id))
    db.execute(delete(ExtractedField).where(ExtractedField.document_id == doc.id))
    kv = extract_generic_kv(out.full_text)
    if not out.tables:
        out.tables = extract_line_items(out.pages)
    db.add(OcrResult(org_id=doc.org_id, document_id=doc.id, engine=out.engine, full_text=out.full_text,
                     pages=out.pages, tables=out.tables, key_values=kv, avg_confidence=out.avg_confidence,
                     processing_ms=out.processing_ms))
    doc_type, conf = classify(out.full_text)
    doc.doc_type = force_type or doc_type
    doc.classification_confidence = 1.0 if force_type else conf
    doc.page_count = out.page_count
    if doc.doc_type == "invoice":
        fields = extract_invoice(out.full_text, out.pages)
    else:
        fields = [{"key": f"kv_{i}", "label": x["key"], "value": x["value"], "confidence": 0.7, "page": None,
                   "bbox": None} for i, x in enumerate(kv[:25])]
    for i, f in enumerate(fields):
        db.add(ExtractedField(org_id=doc.org_id, document_id=doc.id, key=f["key"], label=f["label"],
                              value=f["value"], original_value=f["value"], confidence=f["confidence"],
                              page=f["page"], bbox=f["bbox"], sort_order=i))
    db.flush()
    db.refresh(doc)
    if doc.doc_type == "invoice":
        apply_validation(db, doc)
    doc.status = "processed"
    doc.error = None
    add_event(db, doc, "processed", {"engine": out.engine, "doc_type": doc.doc_type, "fields": len(fields),
                                     "avg_confidence": out.avg_confidence, "ms": out.processing_ms})
    db.flush()
    return doc


def field_map(doc: Document) -> dict:
    return {f.key: f.value for f in doc.fields}


def apply_validation(db: Session, doc: Document) -> list[dict]:
    results = validate_invoice_fields(field_map(doc))
    by_key = {f.key: f for f in doc.fields}
    for r in results:
        f = by_key.get(r["key"])
        if f:
            f.is_valid = r["is_valid"]
            f.validation_message = r["message"]
    db.flush()
    return results


def find_invoice_duplicates(db: Session, doc: Document) -> list[dict]:
    """Duplicate = same file hash, or same invoice number + vendor GSTIN in another document or the AP ledger."""
    fm = field_map(doc)
    dups = []
    if doc.duplicate_of_id:
        dups.append({"type": "identical_file", "document_id": doc.duplicate_of_id})
    inv_no, gstin = fm.get("invoice_number"), fm.get("vendor_gstin")
    if inv_no:
        q = select(ExtractedField).where(ExtractedField.org_id == doc.org_id, ExtractedField.key == "invoice_number",
                                         ExtractedField.value == inv_no, ExtractedField.document_id != doc.id)
        for f in db.scalars(q):
            other = db.get(Document, f.document_id)
            if other is None or other.deleted_at or other.id == doc.duplicate_of_id:
                continue
            ofm = field_map(other)
            if not gstin or not ofm.get("vendor_gstin") or ofm.get("vendor_gstin") == gstin:
                dups.append({"type": "same_invoice_number", "document_id": other.id, "filename": other.filename})
        q2 = select(VendorInvoice).where(VendorInvoice.org_id == doc.org_id, VendorInvoice.invoice_number == inv_no,
                                         VendorInvoice.status == "posted")
        for vi in db.scalars(q2):
            if not gstin or vi.vendor_gstin in (None, gstin):
                dups.append({"type": "already_posted", "vendor_invoice_id": vi.id,
                             "confirmation_ref": vi.confirmation_ref})
    return dups


def correct_field(db: Session, doc: Document, field_id: str, value: str, user_id: str) -> ExtractedField:
    f = next((x for x in doc.fields if x.id == field_id), None)
    if not f:
        raise ValueError("Field not found")
    old = f.value
    f.value = value
    f.confidence = 1.0
    f.corrected_by = user_id
    f.corrected_at = datetime.now(timezone.utc)
    add_event(db, doc, "field_corrected", {"field": f.key, "from": old, "to": value}, user_id)
    if doc.doc_type == "invoice":
        apply_validation(db, doc)
    return f


def compare_documents(a: Document, b: Document) -> list[dict]:
    am, bm = field_map(a), field_map(b)
    keys = list(dict.fromkeys(list(am) + list(bm)))
    return [{"key": k, "a": am.get(k), "b": bm.get(k), "match": (am.get(k) or "").strip().lower() ==
             (bm.get(k) or "").strip().lower()} for k in keys]
