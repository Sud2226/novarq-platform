"""Document classification and structured field extraction from OCR output.

Deterministic, explainable rules (regex + label proximity) with confidence = OCR confidence x rule confidence.
Optionally refined by a configured LLM (see services/llm.py); text is always passed to the LLM as untrusted data.
"""
import re
from datetime import datetime
from typing import Optional

from app.services.gstin import GSTIN_RE, validate_gstin

DOC_TYPES = {
    "invoice": ["tax invoice", "invoice no", "invoice number", "invoice date", "bill to", "gstin", "cgst", "sgst",
                "igst", "hsn", "grand total", "amount due"],
    "purchase_order": ["purchase order", "po number", "po no", "delivery date", "ship to", "order date"],
    "bank_statement": ["statement of account", "account number", "opening balance", "closing balance", "ifsc",
                       "withdrawal", "deposit", "transaction date"],
    "delivery_challan": ["delivery challan", "challan no", "dispatched", "vehicle no", "received by"],
    "kyc": ["permanent account number", "income tax department", "aadhaar", "date of birth", "kyc", "passport"],
    "contract": ["agreement", "hereinafter", "whereas", "terms and conditions", "party", "witness", "governing law"],
    "expense_bill": ["receipt", "bill no", "cash memo", "thank you for", "table no", "fare"],
    "resume": ["curriculum vitae", "resume", "experience", "education", "skills", "objective"],
    "application_form": ["application form", "applicant", "signature of applicant", "declaration"],
}

AMOUNT = r"(?:₹|rs\.?|inr)?\s*([0-9]{1,3}(?:,[0-9]{2,3})*(?:\.[0-9]{1,2})?|[0-9]+(?:\.[0-9]{1,2})?)"
DATE_PATTERNS = [
    (r"\b(\d{1,2}[/-]\d{1,2}[/-]\d{4})\b", ["%d/%m/%Y", "%d-%m-%Y"]),
    (r"\b(\d{4}-\d{2}-\d{2})\b", ["%Y-%m-%d"]),
    (r"\b(\d{1,2}[ -](?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[\s,-]+\d{4})\b",
     ["%d %b %Y", "%d-%b-%Y", "%d %B %Y", "%d-%B-%Y"]),
]


def classify(text: str) -> tuple[str, float]:
    low = text.lower()
    scores = {k: sum(1 for kw in kws if kw in low) for k, kws in DOC_TYPES.items()}
    best = max(scores, key=scores.get)
    if scores[best] == 0:
        return "other", 0.2
    total = sum(scores.values())
    conf = min(0.99, 0.45 + 0.1 * scores[best]) * (scores[best] / total) ** 0.3
    return best, round(conf, 2)


def parse_amount(s: Optional[str]) -> Optional[float]:
    if s is None:
        return None
    s = re.sub(r"[^\d.]", "", str(s))
    try:
        return round(float(s), 2) if s else None
    except ValueError:
        return None


def normalise_date(s: str) -> Optional[str]:
    s = s.strip().replace(",", "")
    for fmt in ["%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d %b %Y", "%d-%b-%Y", "%d %B %Y", "%d-%B-%Y"]:
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def _labelled(text: str, labels: list[str], value_re: str, flags=re.I) -> Optional[re.Match]:
    for lab in labels:
        m = re.search(lab + r"\s*[:#.\-]?\s*(?:no\.?|number)?\s*[:#.\-]?\s*" + value_re, text, flags)
        if m:
            return m
    return None


def _labelled_amount(text: str, labels: list[str]) -> Optional[float]:
    best = None
    for lab in labels:
        for m in re.finditer(lab + r"[^\n\d₹]{0,40}" + AMOUNT, text, re.I):
            v = parse_amount(m.group(1))
            if v is not None:
                best = v  # last occurrence tends to be the summary line
        if best is not None:
            return best
    return None


class Locator:
    """Finds the page + bounding box of a value among OCR words, for highlighting in the review UI."""

    def __init__(self, pages: list):
        self.pages = pages

    def find(self, value) -> tuple[Optional[int], Optional[list], float]:
        if value in (None, ""):
            return None, None, 0.0
        tokens = str(value).split()
        variants = [tokens]
        if isinstance(value, float) or re.fullmatch(r"[\d.]+", str(value)):
            v = float(value)
            variants += [[f"{v:,.2f}"], [f"{v:.2f}"], [f"{v:,.0f}"], [f"{int(v)}"]]
        for p in self.pages:
            words = p.get("words") or []
            norm = [re.sub(r"[₹,:]", "", w["t"]).lower() for w in words]
            for toks in variants:
                tn = [re.sub(r"[₹,:]", "", t).lower() for t in toks]
                n = len(tn)
                for i in range(len(words) - n + 1):
                    if all(norm[i + j] == tn[j] or (j == 0 and norm[i].endswith(tn[0]) and tn[0])
                           for j in range(n)):
                        sel = words[i:i + n]
                        box = [min(w["b"][0] for w in sel), min(w["b"][1] for w in sel),
                               max(w["b"][2] for w in sel), max(w["b"][3] for w in sel)]
                        return p["page"], box, min(w["c"] for w in sel)
        return None, None, 0.0


def extract_invoice(text: str, pages: list) -> list[dict]:
    loc = Locator(pages)
    fields: list[dict] = []

    def add(key, label, value, rule_conf, display=None):
        page, box, ocr_conf = loc.find(display if display is not None else value)
        conf = rule_conf * (ocr_conf if page else 0.85) if value not in (None, "") else 0.0
        fields.append({"key": key, "label": label, "value": None if value is None else str(value),
                       "confidence": round(conf, 3), "page": page, "bbox": box})

    m = _labelled(text, [r"invoice\s*(?:no|number|#)", r"bill\s*(?:no|number)", r"inv\s*no"],
                  r"([A-Z0-9][A-Z0-9/\-]{2,30})")
    add("invoice_number", "Invoice Number", m.group(1) if m else None, 0.95)

    inv_date = None
    for lab in [r"invoice\s*date", r"date\s*of\s*invoice", r"bill\s*date", r"dated?"]:
        for pat, _ in DATE_PATTERNS:
            mm = re.search(lab + r"\s*[:\-]?\s*" + pat, text, re.I)
            if mm:
                inv_date = mm.group(1)
                break
        if inv_date:
            break
    add("invoice_date", "Invoice Date", normalise_date(inv_date) if inv_date else None, 0.93, display=inv_date)

    gstins = list(dict.fromkeys(GSTIN_RE.findall(text.upper())))
    # Supplier GSTIN usually appears first (seller header); buyer GSTIN appears near "Bill To"/"Buyer".
    buyer_gstin = None
    bm = re.search(r"(?:bill\s*to|buyer|billed\s*to|customer)[\s\S]{0,250}?(\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z])",
                   text, re.I)
    if bm:
        buyer_gstin = bm.group(1).upper()
    vendor_gstin = next((g for g in gstins if g != buyer_gstin), None)
    add("vendor_gstin", "Vendor GSTIN", vendor_gstin, 0.95)
    add("buyer_gstin", "Buyer GSTIN", buyer_gstin, 0.9)

    vendor = None
    vm = re.search(r"(?:from|seller|supplier|vendor|sold\s*by)\s*[:\-]\s*([^\n]{3,80})", text, re.I)
    if vm:
        vendor = vm.group(1).strip()
    else:
        for line in text.splitlines():
            line = re.sub(r"\b(tax\s+invoice|invoice|original|duplicate)\b", "", line, flags=re.I).strip(" -|:")
            if len(line) > 3 and not re.search(r"gst|date|page|^no\.|\d{6}", line, re.I) and re.search(r"[A-Za-z]{3}", line):
                vendor = line
                break
    add("vendor_name", "Vendor Name", vendor, 0.75 if vm else 0.55)

    po = _labelled(text, [r"p\.?o\.?\s*(?:no|number)", r"purchase\s*order\s*(?:no|number)?"], r"([A-Z0-9][A-Z0-9/\-]{2,30})")
    add("po_number", "PO Number", po.group(1) if po else None, 0.85)

    subtotal = _labelled_amount(text, [r"sub\s*-?\s*total", r"taxable\s*(?:value|amount)", r"total\s*before\s*tax"])
    cgst = _labelled_amount(text, [r"cgst(?:\s*@?\s*[\d.]+\s*%)?"])
    sgst = _labelled_amount(text, [r"sgst(?:\s*@?\s*[\d.]+\s*%)?", r"utgst(?:\s*@?\s*[\d.]+\s*%)?"])
    igst = _labelled_amount(text, [r"igst(?:\s*@?\s*[\d.]+\s*%)?"])
    total = _labelled_amount(text, [r"grand\s*total", r"total\s*amount\s*(?:payable|due)?", r"amount\s*payable",
                                    r"invoice\s*total", r"net\s*payable", r"total\s*\(?inr\)?"])
    tax = round(sum(x for x in (cgst, sgst, igst) if x), 2) if any((cgst, sgst, igst)) else None
    add("subtotal", "Taxable Value", subtotal, 0.9)
    add("cgst", "CGST", cgst, 0.9)
    add("sgst", "SGST", sgst, 0.9)
    add("igst", "IGST", igst, 0.9)
    fields.append({"key": "tax_amount", "label": "Total Tax", "value": None if tax is None else str(tax),
                   "confidence": 0.9 if tax is not None else 0.0, "page": None, "bbox": None})
    add("total_amount", "Total Amount", total, 0.92)
    return fields


def extract_generic_kv(text: str) -> list[dict]:
    out = []
    for line in text.splitlines():
        m = re.match(r"^\s*([A-Za-z][A-Za-z ./()&-]{1,40})\s*[:\-]\s*(.{1,120})$", line)
        if m and len(out) < 60:
            out.append({"key": m.group(1).strip(), "value": m.group(2).strip()})
    return out


EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_RE = re.compile(r"(?:\+91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}\b|\+?\d[\d\s-]{8,14}\d")


def extract_lead(text: str, from_addr: str = "", from_name: str = "") -> dict:
    email = from_addr or (EMAIL_RE.search(text).group(0) if EMAIL_RE.search(text) else None)
    phone = PHONE_RE.search(text)
    company = None
    cm = re.search(r"(?:company|organisation|organization|firm)\s*(?:name)?\s*[:\-]\s*([^\n]{2,80})", text, re.I)
    if cm:
        company = cm.group(1).strip()
    else:
        cm = re.search(r"\b(?:from|at|with)\s+([A-Z][\w&.]*(?:\s+[A-Z][\w&.]*){0,4}\s+(?:Pvt\.?\s*Ltd\.?|Ltd\.?|LLP|Inc\.?|Enterprises|Traders|Industries))",
                       text)
        if cm:
            company = cm.group(1).strip()
    name = from_name or None
    nm = re.search(r"(?:regards|thanks|sincerely|name)\s*[,:\-]?\s*\n?\s*([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})", text, re.I)
    if not name and nm:
        name = nm.group(1).strip()
    req = None
    rm = re.search(r"(?:require|requirement|need|looking for|interested in|enquir\w* (?:about|for)|quote for)\s*[:\-]?\s*([^\n.]{5,200})",
                   text, re.I)
    if rm:
        req = rm.group(1).strip()
    qty = re.search(r"(\d[\d,]*)\s*(units|pcs|pieces|nos|kg|tons|licenses|users)", text, re.I)
    return {"name": name, "email": email, "phone": phone.group(0).strip() if phone else None, "company": company,
            "requirement": req, "quantity": qty.group(0) if qty else None}


def validate_invoice_fields(fields: dict) -> list[dict]:
    """Returns [{key, is_valid, message}] for field-level validation."""
    res = []
    for k in ("vendor_gstin", "buyer_gstin"):
        if fields.get(k):
            ok, msg = validate_gstin(fields[k])
            res.append({"key": k, "is_valid": ok, "message": msg})
        elif k == "vendor_gstin":
            res.append({"key": k, "is_valid": False, "message": "Vendor GSTIN missing"})
    if not fields.get("invoice_number"):
        res.append({"key": "invoice_number", "is_valid": False, "message": "Invoice number missing"})
    else:
        res.append({"key": "invoice_number", "is_valid": True, "message": "Present"})
    d = fields.get("invoice_date")
    if d:
        try:
            dt = datetime.strptime(d, "%Y-%m-%d")
            ok = dt <= datetime.now()
            res.append({"key": "invoice_date", "is_valid": ok, "message": "Valid date" if ok else "Date is in the future"})
        except ValueError:
            res.append({"key": "invoice_date", "is_valid": False, "message": "Unparseable date"})
    else:
        res.append({"key": "invoice_date", "is_valid": False, "message": "Invoice date missing"})
    total = parse_amount(fields.get("total_amount"))
    if total is None or total <= 0:
        res.append({"key": "total_amount", "is_valid": False, "message": "Total amount missing or not positive"})
    else:
        sub = parse_amount(fields.get("subtotal"))
        tax = sum(x for x in (parse_amount(fields.get(k)) for k in ("cgst", "sgst", "igst")) if x)
        if sub is not None:
            ok = abs(sub + tax - total) <= max(1.0, total * 0.005)
            res.append({"key": "total_amount", "is_valid": ok,
                        "message": "Taxable value + tax matches total" if ok else
                        f"Taxable value {sub:,.2f} + tax {tax:,.2f} != total {total:,.2f}"})
        else:
            res.append({"key": "total_amount", "is_valid": True, "message": "Positive amount"})
    return res


def extract_line_items(pages: list) -> list[dict]:
    """Table extraction from positioned words: finds a header row (Description + Qty/Amount), derives column
    boundaries from header word positions and reads rows until the totals block."""
    tables = []
    for p in pages:
        words = p.get("words") or []
        if not words:
            continue
        lines: list[list[dict]] = []
        for w in sorted(words, key=lambda w: ((w["b"][1] + w["b"][3]) / 2, w["b"][0])):
            cy = (w["b"][1] + w["b"][3]) / 2
            if lines and abs(((lines[-1][0]["b"][1] + lines[-1][0]["b"][3]) / 2) - cy) < 0.006:
                lines[-1].append(w)
            else:
                lines.append([w])
        lines = [sorted(l, key=lambda w: w["b"][0]) for l in lines]
        for i, l in enumerate(lines):
            txt = " ".join(w["t"].lower() for w in l)
            if "description" in txt and ("qty" in txt or "amount" in txt or "quantity" in txt):
                header = [w for w in l]
                starts = [w["b"][0] for w in header]
                names = [w["t"] for w in header]
                rows = [names]
                for l2 in lines[i + 1:]:
                    t2 = " ".join(w["t"].lower() for w in l2)
                    if re.search(r"taxable|sub\s*-?total|grand total|cgst|igst|total", t2):
                        break
                    if not re.search(r"\d", t2):
                        continue
                    cells = [""] * len(starts)
                    for w in l2:
                        idx = max(0, max(j for j, s in enumerate(starts) if w["b"][0] >= s - 0.01) if any(
                            w["b"][0] >= s - 0.01 for s in starts) else 0)
                        cells[idx] = (cells[idx] + " " + w["t"]).strip()
                    rows.append(cells)
                if len(rows) > 1:
                    tables.append({"page": p["page"], "rows": rows, "kind": "line_items"})
                break
    return tables
