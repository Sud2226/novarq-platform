"""GDELT news search (free for any use with attribution): how much Indian coverage a topic already has.

Google News' feed is for personal, non-commercial use, so it is not used.
"""
from __future__ import annotations

import httpx

from ..taxonomy import words_only
from . import SourceError, SourceInfo

INFO = SourceInfo("news", "News coverage (GDELT)", 0, "Number of Indian news articles on a topic in the last 7 days, with headlines",
                  limits="One request every 5 seconds, so only the strongest topics are checked. Source: the GDELT Project (gdeltproject.org).")
PAUSE = 5.5


def coverage(http: httpx.Client, title: str) -> tuple[int, list[dict]]:
    phrase = " ".join(words_only(title).replace("&", " ").replace("'", " ").split())
    query = f'"{phrase}" sourcecountry:IN' if " " in phrase else f"{phrase} sourcecountry:IN"
    r = http.get("https://api.gdeltproject.org/api/v2/doc/doc", params={"query": query, "mode": "artlist", "format": "json", "timespan": "7d", "maxrecords": 250, "sort": "hybridrel"})
    if r.status_code == 429:
        raise SourceError("GDELT asked us to slow down")
    if r.status_code >= 400:
        raise SourceError(f"GDELT answered HTTP {r.status_code}")
    try:
        arts = r.json().get("articles", [])
    except ValueError as e:  # GDELT explains problems (e.g. phrase too short) as plain text
        raise SourceError(r.text.strip()[:160] or "GDELT gave no answer") from e
    return len(arts), [{"url": a["url"], "title": a.get("title", ""), "publisher": a.get("domain", "")} for a in arts[:5] if a.get("url", "").startswith("http")]
