"""X API v2 trends by place, including Mumbai. Paid API: off until a token is set."""
from __future__ import annotations

import httpx

from ...config import get_settings
from ..util import now
from . import Signal, SourceError, SourceInfo

INFO = SourceInfo("x", "X (Twitter)", 180, "Trending topics in India and Mumbai", "X_BEARER_TOKEN", "X charges for API use.")
PLACES = {"23424848": "IN", "2295411": "IN-MH-MUMBAI"}


def configured() -> bool:
    return bool(get_settings().x_bearer_token)


def fetch(http: httpx.Client, db=None) -> tuple[list[Signal], int]:
    if not configured():
        raise SourceError("Add X_BEARER_TOKEN to use X")
    out, at = [], now().replace(minute=0, second=0, microsecond=0)
    for woeid, geo in PLACES.items():
        r = http.get(f"https://api.x.com/2/trends/by/woeid/{woeid}", params={"max_trends": 30, "trend.fields": "trend_name,tweet_count"},
                     headers={"Authorization": f"Bearer {get_settings().x_bearer_token}"})
        if r.status_code >= 400:
            raise SourceError({401: "X rejected the token", 402: "The X account has no API credit", 403: "The X plan doesn't include trends", 429: "X's rate limit was reached"}
                              .get(r.status_code, f"X answered HTTP {r.status_code}"))
        for t in r.json().get("data", []):
            name = t.get("trend_name", "")
            if name:
                out.append(Signal(title=name, source=INFO.key, kind="social", external_id=f"{geo}:{name}"[:200], geo=geo, publisher="X", evidence_title=f"Trending on X in {geo}",
                                  url=f"https://x.com/search?q={httpx.QueryParams({'q': name})['q']}".replace(" ", "%20").replace("#", "%23"),
                                  metrics=[("posts", float(t["tweet_count"]), at)] if t.get("tweet_count") else []))
    return out, len(PLACES)
