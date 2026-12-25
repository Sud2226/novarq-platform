"""Google's public 'Trending now' RSS feed (country and state). Google's Trends API itself is invitation-only."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import datetime
from email.utils import parsedate_to_datetime

import httpx

from ...config import get_settings
from ..util import now
from . import Signal, SourceError, SourceInfo

INFO = SourceInfo("google_trends", "Google Trending Now", 30, "Trending searches for India and Maharashtra, with approximate volume and news links",
                  limits="About 10 searches per region; volumes are Google's rounded figures. No city feed.")
NS = {"ht": "https://trends.google.com/trending/rss"}


def configured() -> bool:
    return True


def _volume(text: str) -> float:
    m = re.match(r"([\d,.]+)\s*([KM]?)", (text or "").upper())
    return float(m.group(1).replace(",", "")) * {"": 1, "K": 1_000, "M": 1_000_000}[m.group(2)] if m else 0.0


def parse(xml: str, geo: str, at: datetime) -> list[Signal]:
    if "<!DOCTYPE" in xml[:500] or "<!ENTITY" in xml:
        raise SourceError("Google returned a web page instead of the feed")
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as e:
        raise SourceError("Google's feed could not be read") from e
    out = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        if not title:
            continue
        try:
            started = parsedate_to_datetime(item.findtext("pubDate") or "").isoformat()
        except (TypeError, ValueError):
            started = None
        news = [{"url": (n.findtext("ht:news_item_url", "", NS) or "").strip(), "title": (n.findtext("ht:news_item_title", "", NS) or "").strip(),
                 "publisher": (n.findtext("ht:news_item_source", "", NS) or "").strip()} for n in item.findall("ht:news_item", NS)]
        out.append(Signal(title=title, source=INFO.key, external_id=f"{geo}:{title}"[:200], geo=geo, publisher="Google Trends",
                          url=f"https://trends.google.com/trending?geo={geo}", evidence_title=f"Trending search in {geo}",
                          context=" ".join(n["title"] for n in news), metrics=[("approx_searches", _volume(item.findtext("ht:approx_traffic", "", NS)), at)],
                          data={"started": started}, more_sources=[n for n in news if n["url"].startswith("http")]))
    return out


def fetch(http: httpx.Client, db=None) -> tuple[list[Signal], int]:
    geos, out, at = [g.strip() for g in get_settings().trends_google_geos.split(",") if g.strip()], [], now().replace(second=0, microsecond=0)
    for geo in geos:
        r = http.get("https://trends.google.com/trending/rss", params={"geo": geo})
        if r.status_code >= 400:
            raise SourceError(f"Google Trends answered HTTP {r.status_code} for {geo}")
        out += parse(r.text, geo, at)
    return out, len(geos)
