"""Upcoming Indian anniversaries from Wikipedia's 'On this day' feed, early enough to prepare a post."""
from __future__ import annotations

import re
from datetime import timedelta

import httpx

from ..util import now
from . import Signal, SourceError, SourceInfo

INFO = SourceInfo("onthisday", "On this day (anniversaries)", 1440, "Indian historical events with an anniversary in the next few days", limits="No popularity figures.")
INDIA = re.compile(r"\b(India|Indian|Bombay|Mumbai|Delhi|Calcutta|Kolkata|Madras|Chennai|Maharashtra|Pune|Punjab|Bengal|Kerala|Gujarat)\b")


def configured() -> bool:
    return True


def fetch(http: httpx.Client, db=None) -> tuple[list[Signal], int]:
    out = []
    for ahead in (2, 3, 4):
        day = now() + timedelta(days=ahead)
        r = http.get(f"https://en.wikipedia.org/api/rest_v1/feed/onthisday/events/{day:%m}/{day:%d}")
        if r.status_code >= 400:
            raise SourceError(f"Wikipedia answered HTTP {r.status_code}")
        for ev in r.json().get("events", []):
            text, year = ev.get("text", ""), ev.get("year")
            if not (year and INDIA.search(text) and 1900 <= year <= 2017):
                continue
            page = (ev.get("pages") or [{}])[0]
            name = (page.get("titles") or {}).get("normalized") or page.get("title", "").replace("_", " ") or text[:80]
            url = ((page.get("content_urls") or {}).get("desktop") or {}).get("page", "")
            years = day.year - year
            out.append(Signal(title=f"{name}: {years} years on {day.day} {day:%B}"[:200], source=INFO.key, kind="anniversary", external_id=f"{year}-{day:%m-%d}:{name}"[:200],
                              url=url, evidence_title=text, publisher="Wikipedia", context=text, category="history", era=f"{str(year)[:3]}0s", nostalgia=True,
                              data={"date": f"{day:%Y-%m-%d}", "year": year, "wiki_title": name, "project": "en.wikipedia"}))
    return out, 3
