"""Research engine: source checking for facts + AI-proposed candidates (never auto-verified)."""
from __future__ import annotations

import html
import re
from datetime import datetime, timezone

import httpx

from ..models import Fact, FactStatus
from .providers import llm
from ..studio import usage

UA = "TimeMachineIndia-SourceCheck/1.0 (+editorial fact checking)"
TAG = re.compile(r"<[^>]+>")


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _terms(fact: Fact) -> list[str]:
    nums = re.findall(r"\d[\d,]*", fact.claim)
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z\-]{3,}", fact.headline or fact.title)]
    return list(dict.fromkeys([n.replace(",", "") for n in nums] + words))[:8]


def public_url(url: str) -> bool:
    """Only ordinary public web addresses: source links can come from an AI or a pasted page."""
    import ipaddress
    import socket
    from urllib.parse import urlsplit

    try:
        u = urlsplit(url)
        if u.scheme not in ("http", "https") or not u.hostname or u.port not in (None, 80, 443):
            return False
        return all(ipaddress.ip_address(i[4][0]).is_global for i in socket.getaddrinfo(u.hostname, None))
    except ValueError:
        return False
    except OSError:
        return True  # unknown host: the request itself will fail and be reported


def _guard(request: httpx.Request) -> None:
    if not public_url(str(request.url)):
        raise httpx.UnsupportedProtocol("Not a public web address")


def check_sources(fact: Fact, client: httpx.Client | None = None) -> dict:
    own = client is None
    client = client or httpx.Client(timeout=20, follow_redirects=True, headers={"User-Agent": UA}, event_hooks={"request": [_guard]})
    results = []
    terms = _terms(fact)
    try:
        for src in fact.sources or []:
            url = src.get("url", "")
            row = {"url": url, "ok": False, "status": None, "matched": [], "missing": terms}
            try:
                r = client.get(url)
                row["status"] = r.status_code
                if r.status_code < 400:
                    text = html.unescape(TAG.sub(" ", r.text)).replace(",", "")
                    low = text.lower()
                    row["matched"] = [t for t in terms if t.lower() in low]
                    row["missing"] = [t for t in terms if t.lower() not in low]
                    row["ok"] = len(row["matched"]) >= max(1, int(len(terms) * 0.5))
            except httpx.HTTPError as e:
                row["error"] = type(e).__name__
            results.append(row)
    finally:
        if own:
            client.close()
    return {"checked_at": datetime.now(timezone.utc).isoformat(), "terms": terms, "results": results,
            "ok": bool(results) and any(r["ok"] for r in results) and all(r["status"] and r["status"] < 400 for r in results)}


PROPOSE_SYSTEM = """You are a careful research assistant for an Indian nostalgia media brand covering 2000-2017.
Propose candidate facts ONLY if you can point to a specific, real, publicly accessible source URL (Wikipedia, reputable Indian
or international newspapers, company press releases, regulators). Prefer dated, checkable statements. Mark scope precisely:
national, mumbai, regional, international_in_india (international trend that became popular in India), or global.
If unsure, omit the item. Never invent prices, dates or URLs. Output JSON only."""


def propose_candidates(year: int, category: str, scope_hint: str = "", n: int = 6) -> list[dict]:
    user = f"""Year: {year}. Category: {category}. {('Scope focus: ' + scope_hint) if scope_hint else ''}
Return {{"candidates": [{{"title": str, "headline": "<=4 words", "claim": "one checkable sentence", "year": int, "year_end": int|null,
"scope": str, "category": "{category}", "narration": "short script-ready line, only facts from the claim",
"memory_line": "short nostalgic line with no new facts", "sources": [{{"url": str, "title": str, "publisher": str}}]}}]}} with up to {n} items."""
    data = usage.text(PROPOSE_SYSTEM, user, area="series")
    out = []
    for c in data.get("candidates", [])[:n]:
        if not c.get("sources"):
            continue
        c["id"] = f"ai-{c.get('year', year)}-{slugify(c.get('title', 'fact'))[:50]}"
        c["status"] = FactStatus.candidate.value
        c["verification_note"] = f"AI-proposed by {llm.engine_label()}; sources not yet checked."
        out.append(c)
    return out
