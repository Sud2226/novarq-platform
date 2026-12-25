"""Reddit Data API. Reddit requires approval, and a contract for commercial use: off until you confirm you have it."""
from __future__ import annotations

import httpx

from ...config import get_settings
from ..util import UA, now
from . import Signal, SourceError, SourceInfo

INFO = SourceInfo("reddit", "Reddit", 180, "Popular discussions in Indian communities", "REDDIT_CLIENT_ID, REDDIT_CLIENT_SECRET and REDDIT_COMMERCIAL_APPROVED=1",
                  "Reddit must approve the app, and commercial use needs a contract.")


def configured() -> bool:
    s = get_settings()
    return bool(s.reddit_client_id and s.reddit_client_secret and s.reddit_commercial_approved)


def fetch(http: httpx.Client, db=None) -> tuple[list[Signal], int]:
    s = get_settings()
    if not configured():
        raise SourceError("Reddit needs approved credentials and REDDIT_COMMERCIAL_APPROVED=1")
    r = http.post("https://www.reddit.com/api/v1/access_token", data={"grant_type": "client_credentials"}, auth=(s.reddit_client_id, s.reddit_client_secret), headers={"User-Agent": UA})
    if r.status_code >= 400 or "access_token" not in r.json():
        raise SourceError("Reddit rejected the credentials")
    head, out, at = {"Authorization": f"Bearer {r.json()['access_token']}", "User-Agent": UA}, [], now().replace(minute=0, second=0, microsecond=0)
    subs = [x.strip() for x in s.trends_subreddits.split(",") if x.strip()]
    for sub in subs:
        r = http.get(f"https://oauth.reddit.com/r/{sub}/hot", params={"limit": 15, "raw_json": 1}, headers=head)
        if r.status_code >= 400:
            raise SourceError(f"Reddit answered HTTP {r.status_code} for r/{sub}")
        for c in r.json().get("data", {}).get("children", []):
            d = c["data"]
            if d.get("stickied") or d.get("over_18"):
                continue
            out.append(Signal(title=d["title"][:200], source=INFO.key, kind="social", external_id=d["id"], url=f"https://www.reddit.com{d['permalink']}", publisher=f"r/{sub}",
                              evidence_title=d["title"], geo="IN-MH-MUMBAI" if sub.lower() == "mumbai" else "IN", metrics=[("score", float(d.get("score") or 0), at)]))
    return out, len(subs) + 1
