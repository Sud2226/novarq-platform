"""YouTube Data API: popular videos in India and recent videos on nostalgia searches.

YouTube's policies: statistics are shown exactly as returned, never used in a score or growth figure, and are
deleted after 30 days (see collect.purge).
"""
from __future__ import annotations

from datetime import timedelta

import httpx

from ...config import get_settings
from ..util import now, units_today
from . import Signal, SourceError, SourceInfo

INFO = SourceInfo("youtube", "YouTube", 360, "Popular videos in India and recent videos on nostalgia searches", "YOUTUBE_API_KEY",
                  "The popular chart covers music, films and gaming. Shorts are not marked by the API; videos up to 3 minutes are shown as 'short'. View counts are displayed but not scored.")
API = "https://www.googleapis.com/youtube/v3"


def configured() -> bool:
    return bool(get_settings().youtube_api_key)


def _get(http: httpx.Client, path: str, **params) -> dict:
    r = http.get(f"{API}/{path}", params=params, headers={"X-Goog-Api-Key": get_settings().youtube_api_key})
    if r.status_code >= 400:
        try:
            err = r.json()["error"]
            reason = (err.get("errors") or [{}])[0].get("reason") or err.get("status", "")
        except (ValueError, KeyError, TypeError):
            reason = ""
        raise SourceError({"quotaExceeded": "YouTube's daily quota is used up", "keyInvalid": "YouTube rejected the API key",
                           "badRequest": "YouTube rejected the API key or request"}.get(reason, f"YouTube answered HTTP {r.status_code} {reason}".strip()))
    return r.json()


def _seconds(iso: str) -> int:
    import re

    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    d, h, mi, s = (int(x or 0) for x in m.groups()) if m else (0, 0, 0, 0)
    return d * 86400 + h * 3600 + mi * 60 + s


def _signal(v: dict, query: str) -> Signal:
    sn, st = v["snippet"], v.get("statistics", {})
    secs = _seconds(v.get("contentDetails", {}).get("duration", ""))
    return Signal(title=sn["title"][:200], source=INFO.key, kind="video", external_id=v["id"], url=f"https://www.youtube.com/watch?v={v['id']}", evidence_title=sn["title"],
                  publisher=sn.get("channelTitle", ""), context=" ".join([query, *sn.get("tags", [])[:15]]),
                  metrics=[(m, float(st[f]), now().replace(minute=0, second=0, microsecond=0)) for m, f in (("views", "viewCount"), ("likes", "likeCount"), ("comments", "commentCount")) if f in st],
                  data={"published_at": sn.get("publishedAt"), "tags": sn.get("tags", [])[:15], "seconds": secs, "short": 0 < secs <= 180, "query": query,
                        "description": sn.get("description", "")[:300]})


def fetch(http: httpx.Client, db) -> tuple[list[Signal], int]:
    s = get_settings()
    if not configured():
        raise SourceError("Add YOUTUBE_API_KEY to use YouTube")
    used, units = units_today(db, INFO.key), 0
    part = "snippet,statistics,contentDetails"
    out = [_signal(v, "") for v in _get(http, "videos", part=part, chart="mostPopular", regionCode="IN", maxResults=25).get("items", [])]
    units += 1
    after = (now() - timedelta(days=14)).strftime("%Y-%m-%dT%H:%M:%SZ")
    for q in [q.strip() for q in s.trends_youtube_queries.split("|") if q.strip()]:
        if used + units + 101 > s.trends_youtube_daily_units:
            break
        found = _get(http, "search", part="id", q=q, type="video", order="viewCount", regionCode="IN", publishedAfter=after, maxResults=8)
        ids = [i["id"]["videoId"] for i in found.get("items", []) if i.get("id", {}).get("videoId")]
        units += 100
        if ids:
            out += [_signal(v, q) for v in _get(http, "videos", part=part, id=",".join(ids)).get("items", [])]
            units += 1
    return out, units
