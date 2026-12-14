"""Email ingestion (IMAP or .eml import), intent classification, routing, drafts and approved sending (SMTP)."""
import email
import imaplib
import re
import smtplib
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import parseaddr, getaddresses, parsedate_to_datetime
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.crypto import decrypt_str
from app.models import Email, Integration, Credential, Department, OutboundEmail
from app.services.documents import store_document
from app.services.filecheck import ALLOWED, ext_of
from app.services.extraction import EMAIL_RE

INTENTS = {
    "invoice": ["invoice", "bill attached", "tax invoice", "payment due", "gst invoice", "amount payable"],
    "purchase_order": ["purchase order", "po attached", "po no", "order confirmation"],
    "sales_enquiry": ["enquiry", "inquiry", "quotation", "quote", "pricing", "interested in", "looking for",
                      "requirement", "demo", "price list"],
    "support": ["issue", "problem", "not working", "complaint", "error", "help", "broken", "refund"],
    "payment": ["payment", "remittance", "utr", "transferred", "paid"],
    "hr": ["resume", "cv attached", "job application", "candidate", "interview", "leave application"],
}
DEPT_FOR_INTENT = {"invoice": "Accounts", "purchase_order": "Purchase", "sales_enquiry": "Sales",
                   "support": "Customer Support", "payment": "Accounts", "hr": "HR"}
URGENT = ["urgent", "asap", "immediately", "overdue", "final notice", "escalat", "critical", "today itself"]


def classify_email(subject: str, body: str, attachment_names: list[str]) -> dict:
    text = f"{subject}\n{body}\n{' '.join(attachment_names)}".lower()
    scores = {k: sum(text.count(kw) for kw in kws) for k, kws in INTENTS.items()}
    # subject matches weigh more
    for k, kws in INTENTS.items():
        scores[k] += sum(2 for kw in kws if kw in subject.lower())
    best = max(scores, key=scores.get)
    total = sum(scores.values())
    intent = best if scores[best] > 0 else "general"
    conf = round(scores[best] / total, 2) if total else 0.3
    urgent = any(u in text for u in URGENT)
    return {"intent": intent, "confidence": conf, "category": DEPT_FOR_INTENT.get(intent, "General"),
            "is_urgent": urgent}


def _body_text(msg: email.message.Message) -> str:
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain" and "attachment" not in str(part.get("Content-Disposition", "")):
                return part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", errors="replace")
        for part in msg.walk():
            if part.get_content_type() == "text/html":
                html = part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", errors="replace")
                return re.sub(r"<[^>]+>", " ", html)
        return ""
    payload = msg.get_payload(decode=True) or b""
    return payload.decode(msg.get_content_charset() or "utf-8", errors="replace")


def ingest_raw(db: Session, org_id: str, raw: bytes, *, source="import", integration_id=None,
               user_id=None) -> tuple[Email, bool]:
    """Parse an RFC822 message, store attachments as documents. Returns (email, created)."""
    msg = email.message_from_bytes(raw)
    message_id = (msg.get("Message-ID") or "").strip() or f"<local-{hash(raw)}@novarq>"
    existing = db.scalar(select(Email).where(Email.org_id == org_id, Email.message_id == message_id))
    if existing:
        return existing, False
    name, addr = parseaddr(msg.get("From", ""))
    try:
        received = parsedate_to_datetime(msg.get("Date")) if msg.get("Date") else datetime.now(timezone.utc)
    except Exception:
        received = datetime.now(timezone.utc)
    subject = str(email.header.make_header(email.header.decode_header(msg.get("Subject", ""))))
    body = _body_text(msg)
    em = Email(org_id=org_id, integration_id=integration_id, message_id=message_id, from_addr=addr.lower(),
               from_name=name or None, to_addrs=[a for _, a in getaddresses(msg.get_all("To", []))],
               subject=subject[:500], body_text=body[:100000], received_at=received, source=source)
    db.add(em)
    db.flush()
    atts = []
    for part in msg.walk():
        fn = part.get_filename()
        if not fn or part.get_content_maintype() == "multipart":
            continue
        data = part.get_payload(decode=True) or b""
        item = {"filename": fn, "content_type": part.get_content_type(), "size": len(data)}
        ext = ext_of(fn)
        if ext in ALLOWED and ext != ".eml" and data:
            magic_ok = not ALLOWED[ext][1] or any(data.startswith(m) for m in ALLOWED[ext][1])
            if magic_ok:
                doc = store_document(db, org_id, fn, data, ALLOWED[ext][0], source="email", user_id=user_id,
                                     email_id=em.id)
                item["document_id"] = doc.id
            else:
                item["skipped"] = "content does not match extension"
        else:
            item["skipped"] = "unsupported attachment type"
        atts.append(item)
    em.attachments = atts
    c = classify_email(subject, body, [a["filename"] for a in atts])
    em.intent, em.intent_confidence, em.category, em.is_urgent = c["intent"], c["confidence"], c["category"], c["is_urgent"]
    dept = db.scalar(select(Department).where(Department.org_id == org_id, Department.name == c["category"],
                                              Department.deleted_at.is_(None)))
    em.routed_department_id = dept.id if dept else None
    db.flush()
    return em, True


def _imap_login(db: Session, integ: Integration) -> imaplib.IMAP4:
    cfg = integ.config or {}
    cred = db.get(Credential, integ.credential_id) if integ.credential_id else None
    if not cred:
        raise RuntimeError("No credential attached to this mailbox")
    host, port = cfg.get("host") or ("imap.gmail.com" if integ.type == "gmail" else "outlook.office365.com"), int(cfg.get("port", 993))
    conn = imaplib.IMAP4_SSL(host, port, timeout=30)
    secret = decrypt_str(cred.encrypted_secret)
    user = cred.username or cfg.get("username")
    if cred.kind == "oauth_token":
        auth = f"user={user}\x01auth=Bearer {secret}\x01\x01"
        conn.authenticate("XOAUTH2", lambda _: auth.encode())
    else:
        conn.login(user, secret)
    return conn


def test_imap(db: Session, integ: Integration) -> str:
    conn = _imap_login(db, integ)
    typ, data = conn.select((integ.config or {}).get("folder", "INBOX"), readonly=True)
    conn.logout()
    return f"Connected. {data[0].decode() if data and data[0] else 0} messages in folder."


def poll_mailbox(db: Session, integ: Integration, limit: int = 25) -> list[Email]:
    conn = _imap_login(db, integ)
    conn.select((integ.config or {}).get("folder", "INBOX"), readonly=True)
    since = (integ.last_synced_at or datetime.now(timezone.utc)).strftime("%d-%b-%Y")
    typ, data = conn.search(None, f'(SINCE "{since}")')
    ids = data[0].split()[-limit:] if data and data[0] else []
    created = []
    for i in ids:
        typ, msgdata = conn.fetch(i, "(BODY.PEEK[])")
        raw = msgdata[0][1] if msgdata and msgdata[0] else None
        if raw:
            em, new = ingest_raw(db, integ.org_id, raw, source="imap", integration_id=integ.id)
            if new:
                created.append(em)
    conn.logout()
    integ.last_synced_at = datetime.now(timezone.utc)
    return created


def draft_reply(em: Email) -> str:
    """Template-based draft (LLM refinement optional). Never sent without approval."""
    greet = f"Dear {em.from_name.split()[0]}," if em.from_name else "Hello,"
    bodies = {
        "invoice": "Thank you for your invoice. It has been received by our accounts team and is being processed. "
                   "We will confirm once it has been verified and approved.",
        "purchase_order": "Thank you for your purchase order. Our team is reviewing it and will confirm availability "
                          "and delivery timelines shortly.",
        "sales_enquiry": "Thank you for your enquiry. A member of our sales team has been assigned and will contact "
                         "you within one business day with details and pricing.",
        "support": "Thank you for reaching out. We have logged your request and our support team will get back to "
                   "you shortly.",
        "payment": "Thank you for the payment information. Our accounts team will reconcile it and confirm.",
        "hr": "Thank you for your email. Our HR team will review it and respond.",
    }
    return f"{greet}\n\n{bodies.get(em.intent or '', 'Thank you for your email. We will get back to you shortly.')}\n\nRegards"


def smtp_integration(db: Session, org_id: str) -> Optional[Integration]:
    return db.scalar(select(Integration).where(Integration.org_id == org_id, Integration.type == "smtp",
                                               Integration.status == "connected", Integration.deleted_at.is_(None)))


def send_outbound(db: Session, out: OutboundEmail, attachments: list[tuple[str, bytes]] = ()) -> None:
    """Sends an APPROVED outbound email via the org's SMTP integration. Raises if not configured/approved."""
    if out.status != "approved":
        raise PermissionError("Email must be approved before sending")
    integ = smtp_integration(db, out.org_id)
    if not integ:
        raise RuntimeError("No connected SMTP integration. Configure one under Integrations to enable sending.")
    cfg = integ.config or {}
    cred = db.get(Credential, integ.credential_id) if integ.credential_id else None
    msg = EmailMessage()
    msg["From"] = cfg.get("from_address") or (cred.username if cred else "")
    msg["To"] = ", ".join(a for a in out.to_addrs if EMAIL_RE.fullmatch(a))
    msg["Subject"] = out.subject
    msg.set_content(out.body)
    for fn, data in attachments:
        msg.add_attachment(data, maintype="application", subtype="octet-stream", filename=fn)
    with smtplib.SMTP(cfg.get("host"), int(cfg.get("port", 587)), timeout=30) as s:
        s.starttls()
        if cred:
            s.login(cred.username, decrypt_str(cred.encrypted_secret))
        s.send_message(msg)
    out.status = "sent"
    out.sent_at = datetime.now(timezone.utc)
