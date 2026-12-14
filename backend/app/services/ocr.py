"""OCR & text extraction.

- PDF: PyMuPDF text layer when present; pages without a text layer are rendered at 300 DPI,
  pre-processed with OpenCV (grayscale, denoise, adaptive threshold, deskew) and read with Tesseract.
- Images (PNG/JPG/TIFF incl. multi-page): OpenCV + Tesseract.
- DOCX: python-docx paragraphs and tables. XLSX: openpyxl sheets as tables.
Output: per-page words with bounding boxes (normalised 0..1) and confidence, full text, tables.
"""
import io
import time
from dataclasses import dataclass, field

import cv2
import fitz  # PyMuPDF
import numpy as np
import pytesseract
from PIL import Image

from app.core.config import settings

if settings.tesseract_cmd:
    pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd


@dataclass
class OcrOutput:
    engine: str
    full_text: str
    pages: list = field(default_factory=list)
    tables: list = field(default_factory=list)
    avg_confidence: float = 0.0
    page_count: int = 0
    processing_ms: int = 0


def _preprocess(img: np.ndarray) -> np.ndarray:
    gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY) if img.ndim == 3 else img
    gray = cv2.fastNlMeansDenoising(gray, h=10)
    # deskew using minimum-area rectangle of dark pixels
    thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)[1]
    coords = np.column_stack(np.where(thresh > 0))
    if len(coords) > 50:
        angle = cv2.minAreaRect(coords)[-1]
        angle = -(90 + angle) if angle < -45 else -angle
        if angle > 45:
            angle -= 90
        if 0.3 < abs(angle) < 15:
            h, w = gray.shape
            m = cv2.getRotationMatrix2D((w // 2, h // 2), angle, 1.0)
            gray = cv2.warpAffine(gray, m, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    return cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 15)


def _tesseract_page(img: np.ndarray, page_no: int) -> dict:
    h, w = img.shape[:2]
    proc = _preprocess(img)
    data = pytesseract.image_to_data(proc, output_type=pytesseract.Output.DICT, config="--oem 1 --psm 6")
    words, lines = [], {}
    for i, text in enumerate(data["text"]):
        t = (text or "").strip()
        conf = float(data["conf"][i])
        if not t or conf < 0:
            continue
        x, y, bw, bh = data["left"][i], data["top"][i], data["width"][i], data["height"][i]
        words.append({"t": t, "c": round(conf / 100, 3), "b": [x / w, y / h, (x + bw) / w, (y + bh) / h]})
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        lines.setdefault(key, []).append(t)
    text = "\n".join(" ".join(v) for v in lines.values())
    return {"page": page_no, "width": w, "height": h, "method": "tesseract", "words": words, "text": text}


def _pdf(data: bytes) -> OcrOutput:
    doc = fitz.open(stream=data, filetype="pdf")
    pages, tables, engines = [], [], set()
    for pno, page in enumerate(doc, start=1):
        pw, ph = page.rect.width, page.rect.height
        raw_words = page.get_text("words")
        if len("".join(w[4] for w in raw_words)) >= 20:
            engines.add("pymupdf")
            words = [{"t": w[4], "c": 0.99, "b": [w[0] / pw, w[1] / ph, w[2] / pw, w[3] / ph]} for w in raw_words]
            pages.append({"page": pno, "width": pw, "height": ph, "method": "text-layer", "words": words,
                          "text": page.get_text("text")})
            try:
                for t in page.find_tables().tables:
                    rows = [[(c or "").strip() for c in r] for r in t.extract()]
                    if rows and len(rows) > 1:
                        tables.append({"page": pno, "rows": rows})
            except Exception:
                pass
        else:
            engines.add("tesseract")
            pix = page.get_pixmap(dpi=300)
            img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
            if pix.n == 4:
                img = cv2.cvtColor(img, cv2.COLOR_RGBA2RGB)
            pages.append(_tesseract_page(img, pno))
    return _finish("+".join(sorted(engines)) or "pymupdf", pages, tables, len(doc))


def _image(data: bytes) -> OcrOutput:
    im = Image.open(io.BytesIO(data))
    pages = []
    n = getattr(im, "n_frames", 1)
    for i in range(n):
        im.seek(i)
        arr = np.array(im.convert("RGB"))
        pages.append(_tesseract_page(arr, i + 1))
    return _finish("tesseract", pages, [], n)


def _docx(data: bytes) -> OcrOutput:
    import docx
    d = docx.Document(io.BytesIO(data))
    text = "\n".join(p.text for p in d.paragraphs)
    tables = [{"page": 1, "rows": [[c.text.strip() for c in r.cells] for r in t.rows]} for t in d.tables]
    for t in tables:
        text += "\n" + "\n".join(" | ".join(r) for r in t["rows"])
    page = {"page": 1, "width": 1, "height": 1, "method": "docx", "words": [], "text": text}
    return _finish("python-docx", [page], tables, 1, default_conf=0.99)


def _xlsx(data: bytes) -> OcrOutput:
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    tables, texts = [], []
    for ws in wb.worksheets:
        rows = [["" if v is None else str(v) for v in r] for r in ws.iter_rows(values_only=True)]
        rows = [r for r in rows if any(c for c in r)]
        tables.append({"page": 1, "sheet": ws.title, "rows": rows})
        texts.append(f"[{ws.title}]\n" + "\n".join(" | ".join(r) for r in rows))
    page = {"page": 1, "width": 1, "height": 1, "method": "xlsx", "words": [], "text": "\n".join(texts)}
    return _finish("openpyxl", [page], tables, 1, default_conf=0.99)


def _finish(engine, pages, tables, count, default_conf=None) -> OcrOutput:
    confs = [w["c"] for p in pages for w in p["words"]]
    avg = (sum(confs) / len(confs)) if confs else (default_conf or 0.0)
    return OcrOutput(engine=engine, full_text="\n\n".join(p["text"] for p in pages), pages=pages, tables=tables,
                     avg_confidence=round(avg, 3), page_count=count)


def run_ocr(data: bytes, filename: str) -> OcrOutput:
    t0 = time.time()
    ext = filename.rsplit(".", 1)[-1].lower()
    if ext == "pdf":
        out = _pdf(data)
    elif ext in ("png", "jpg", "jpeg", "tif", "tiff"):
        out = _image(data)
    elif ext == "docx":
        out = _docx(data)
    elif ext == "xlsx":
        out = _xlsx(data)
    elif ext == "csv":
        text = data.decode("utf-8", errors="replace")
        import csv
        rows = list(csv.reader(io.StringIO(text)))
        out = _finish("csv", [{"page": 1, "width": 1, "height": 1, "method": "csv", "words": [], "text": text}],
                      [{"page": 1, "rows": rows}], 1, default_conf=0.99)
    else:
        raise ValueError(f"Unsupported file type: {ext}")
    out.processing_ms = int((time.time() - t0) * 1000)
    return out


def render_page_png(data: bytes, filename: str, page: int, dpi: int = 110) -> bytes:
    ext = filename.rsplit(".", 1)[-1].lower()
    if ext == "pdf":
        doc = fitz.open(stream=data, filetype="pdf")
        return doc[page - 1].get_pixmap(dpi=dpi).tobytes("png")
    if ext in ("png", "jpg", "jpeg", "tif", "tiff"):
        im = Image.open(io.BytesIO(data))
        if getattr(im, "n_frames", 1) > 1:
            im.seek(page - 1)
        im = im.convert("RGB")
        im.thumbnail((1400, 1800))
        buf = io.BytesIO()
        im.save(buf, "PNG")
        return buf.getvalue()
    raise ValueError("No visual preview for this file type")
