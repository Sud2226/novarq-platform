"""Real photographs with a usable licence, from Wikimedia Commons."""
from __future__ import annotations

import html
import re

import cv2
import httpx
import numpy as np

from ..trends.sources import SourceError
from ..trends.util import http_client

API = "https://commons.wikimedia.org/w/api.php"
OK = re.compile(r"^(cc0|public domain|pd\b|pd-|cc[ -]by([ -]sa)?([ -]\d\.\d)?( [a-z]{2,4})?$|no restrictions)", re.I)  # free for commercial use and changes


def _plain(v: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", v or ""))).strip()


def _row(p: dict) -> dict | None:
    info = (p.get("imageinfo") or [{}])[0]
    meta = {k: _plain(str(v.get("value", ""))) for k, v in (info.get("extmetadata") or {}).items()}
    lic = meta.get("LicenseShortName", "")
    if not OK.search(lic) or not (info.get("mime") or "").startswith("image/") or info.get("mime") == "image/svg+xml" or (info.get("width") or 0) < 700:
        return None
    return {"page_id": p["pageid"], "title": p["title"].removeprefix("File:").rsplit(".", 1)[0], "thumb": info.get("thumburl", ""), "page": info.get("descriptionurl", ""), "author": meta.get("Artist") or "Unknown author", "license": lic,
            "license_url": meta.get("LicenseUrl", ""), "date": meta.get("DateTimeOriginal", "")[:40], "width": info.get("width"), "height": info.get("height"), "share_alike": "sa" in lic.lower()}


def _query(http: httpx.Client, width: int, **params) -> list[dict]:
    r = http.get(API, params={"action": "query", "format": "json", "formatversion": 2, "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": width, **params})
    if r.status_code >= 400:
        raise SourceError(f"Wikimedia Commons answered HTTP {r.status_code}")
    return (r.json().get("query") or {}).get("pages") or []


def search(query: str) -> list[dict]:
    with http_client() as http:
        pages = _query(http, 400, generator="search", gsrsearch=f"{query} filetype:bitmap", gsrnamespace=6, gsrlimit=30)
    return [x for x in map(_row, sorted(pages, key=lambda p: p.get("index", 0))) if x]


def fetch(page_id: int) -> tuple[np.ndarray, dict]:
    with http_client() as http:
        pages = _query(http, 1920, pageids=page_id)
        row = _row(pages[0]) if pages and not pages[0].get("missing") else None
        if row is None:
            raise SourceError("This photo's licence doesn't allow reuse, or it no longer exists")
        if not row["thumb"].startswith("https://upload.wikimedia.org/"):
            raise SourceError("Unexpected address for this photo")
        r = http.get(row["thumb"])
        if r.status_code >= 400 or len(r.content) > 30_000_000:
            raise SourceError("The photo couldn't be downloaded")
    img = cv2.imdecode(np.frombuffer(r.content, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise SourceError("The photo couldn't be read")
    return img, row


def credit(row: dict) -> str:
    return f"{row['title']}, {row['author']}, {row['license']}, Wikimedia Commons"
