"""Wikimedia page views: what India reads today, and spikes on nostalgia subjects. Open data, no key."""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import httpx
from sqlalchemy import select

from ...config import get_settings
from ..models import WatchTerm
from ..taxonomy import classify
from ..util import now
from . import Signal, SourceError, SourceInfo

INFO = SourceInfo("wikipedia", "Wikipedia readership", 720, "Most-read articles in India and in Marathi, and daily growth for the nostalgia watchlist",
                  limits="Daily figures, one to two days behind. Marathi readers are counted by language, not by state.")
BASE = "https://wikimedia.org/api/rest_v1/metrics/pageviews"
SKIP = (":", "Main_Page", "मुखपृष्ठ")
PAUSE = 0.15


def configured() -> bool:
    return True


def _get(http: httpx.Client, path: str) -> dict | None:
    r = http.get(f"{BASE}/{path}")
    if r.status_code == 404:
        return None
    if r.status_code == 429:
        raise SourceError("Wikimedia asked us to slow down; trying again next time")
    if r.status_code >= 400:
        raise SourceError(f"Wikimedia answered HTTP {r.status_code}")
    return r.json()


def _latest_top(http: httpx.Client, path: str) -> tuple[list[dict], datetime] | None:
    for back in (1, 2, 3):
        day = (now() - timedelta(days=back)).replace(hour=0, minute=0, second=0, microsecond=0)
        body = _get(http, f"{path}/{day:%Y/%m/%d}")
        if body and body.get("items"):
            return body["items"][0].get("articles", []), day
    return None


def daily_views(http: httpx.Client, project: str, title: str, days: int = 9) -> list[tuple[str, float, datetime]]:
    end = now() - timedelta(days=1)
    body = _get(http, f"per-article/{project}/all-access/user/{quote(title.replace(' ', '_'), safe='')}/daily/{end - timedelta(days=days):%Y%m%d}/{end:%Y%m%d}")
    return [("views_daily", float(i["views"]), datetime.strptime(i["timestamp"][:8], "%Y%m%d").replace(tzinfo=timezone.utc))
            for i in (body or {}).get("items", [])]


def article_url(project: str, title: str) -> str:
    return f"https://{project}.org/wiki/{quote(title.replace(' ', '_'), safe='()_,')}"


def fetch(http: httpx.Client, db) -> tuple[list[Signal], int]:
    out, units, limit = [], 0, get_settings().trends_wikipedia_top
    tops = [("top-per-country/IN/all-access", "IN", "", "views_ceil"), ("top/mr.wikipedia/all-access", "LANG-MR", "mr.wikipedia", "views")]
    for path, geo, fixed, field in tops:
        got = _latest_top(http, path)
        units += 1
        if not got:
            continue
        rows, day = got
        rows = [a for a in rows if not any(x in a["article"] for x in SKIP)][:limit]
        for a in rows:
            project, title = fixed or a.get("project", "en.wikipedia"), a["article"].replace("_", " ")
            known = classify(title)
            metrics = [("views_daily", float(a.get(field) or 0), day)]
            if known["category"] != "other" and not known["sensitive_reason"]:  # growth only where it can matter
                time.sleep(PAUSE)
                metrics = daily_views(http, project, title) or metrics
                units += 1
            out.append(Signal(title=title, source=INFO.key, kind="reading", external_id=f"{project}:{title}"[:200], geo=geo, url=article_url(project, title),
                              evidence_title=f"Among the most-read articles ({'India' if geo == 'IN' else 'Marathi Wikipedia'})", publisher="Wikipedia",
                              metrics=metrics, data={"project": project, "wiki_title": title}))
    for w in db.scalars(select(WatchTerm).where(WatchTerm.active.is_(True))).all():
        time.sleep(PAUSE)
        views = daily_views(http, w.project, w.wiki_title)
        units += 1
        w.last_error = "" if views else "No page views found: check the exact article title"
        if views:
            out.append(Signal(title=w.term, source=INFO.key, kind="nostalgia", external_id=f"{w.project}:{w.wiki_title}"[:200], url=article_url(w.project, w.wiki_title),
                              geo="LANG-MR" if w.project.startswith("mr.") else "GLOBAL", evidence_title="Daily readers of the Wikipedia article (all countries)", publisher="Wikipedia",
                              category=w.category, era=w.era, nostalgia=True, metrics=views, data={"project": w.project, "wiki_title": w.wiki_title}))
    return out, units


def article_text(http: httpx.Client, project: str, title: str, limit: int = 14_000) -> tuple[str, str] | None:
    """(canonical title, plain text) through the official API."""
    r = http.get(f"https://{project}.org/w/api.php", params={"action": "query", "prop": "extracts", "explaintext": 1, "redirects": 1, "format": "json",
                                                             "formatversion": 2, "titles": title})
    if r.status_code >= 400:
        raise SourceError(f"Wikipedia answered HTTP {r.status_code}")
    pages = (r.json().get("query") or {}).get("pages") or []
    if not pages or pages[0].get("missing") or not pages[0].get("extract"):
        return None
    return pages[0]["title"], pages[0]["extract"][:limit]


def find_article(http: httpx.Client, query: str) -> str | None:
    r = http.get("https://en.wikipedia.org/w/api.php", params={"action": "query", "list": "search", "srsearch": query, "srlimit": 1, "format": "json", "formatversion": 2})
    if r.status_code >= 400:
        raise SourceError(f"Wikipedia answered HTTP {r.status_code}")
    hits = (r.json().get("query") or {}).get("search") or []
    return hits[0]["title"] if hits else None
