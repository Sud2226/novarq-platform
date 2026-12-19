"""Instagram API with Instagram Login (graph.instagram.com) — OAuth + publishing + insights.

Flow (per Meta's Content Publishing docs):
  1. POST /{ig_id}/media  media_type=REELS, video_url=<public https>, caption, share_to_feed, [cover_url], [is_ai_generated]
  2. GET  /{container_id}?fields=status_code,status   until FINISHED (or ERROR / EXPIRED)
  3. POST /{ig_id}/media_publish  creation_id=<container_id>
  4. GET  /{media_id}?fields=permalink,timestamp
Instagram has no native scheduling for API posts, so the studio's scheduler calls this at the chosen time.
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx

from ..config import get_settings

AUTHORIZE_URL = "https://www.instagram.com/oauth/authorize"
TOKEN_URL = "https://api.instagram.com/oauth/access_token"
RETRYABLE_CODES = {1, 2, 4, 17, 32, 341, 613, 80002}
RATE_LIMIT_SUBCODES = {2207042}


class IGError(RuntimeError):
    def __init__(self, message: str, status: int | None = None, code: int | None = None,
                 subcode: int | None = None, retryable: bool = False, payload: dict | None = None):
        super().__init__(message)
        self.status, self.code, self.subcode, self.retryable, self.payload = status, code, subcode, retryable, payload or {}


def http_client() -> httpx.Client:  # patched in tests
    return httpx.Client(timeout=60)


def _raise_for(r: httpx.Response) -> dict:
    try:
        body = r.json()
    except ValueError:
        body = {"raw": r.text[:500]}
    if r.status_code < 400 and "error" not in body:
        return body
    err = body.get("error", {}) if isinstance(body, dict) else {}
    code, sub = err.get("code"), err.get("error_subcode")
    retryable = r.status_code >= 500 or bool(err.get("is_transient")) or code in RETRYABLE_CODES or sub in RATE_LIMIT_SUBCODES
    msg = err.get("error_user_msg") or err.get("message") or f"HTTP {r.status_code}"
    raise IGError(f"Instagram API error: {msg}", r.status_code, code, sub, retryable, body)


# ------------------------------------------------------------------ OAuth
def authorize_url(state: str) -> str:
    s = get_settings()
    if not (s.instagram_app_id and s.instagram_app_secret):
        raise IGError("INSTAGRAM_APP_ID / INSTAGRAM_APP_SECRET are not configured")
    q = {"client_id": s.instagram_app_id, "redirect_uri": s.instagram_redirect_uri, "response_type": "code",
         "scope": s.instagram_scopes, "state": state, "force_reauth": "true"}
    return f"{AUTHORIZE_URL}?{urlencode(q)}"


def exchange_code(code: str, client: httpx.Client) -> dict:
    s = get_settings()
    code = code.split("#")[0]  # Instagram appends '#_' to the redirect
    r = client.post(TOKEN_URL, data={"client_id": s.instagram_app_id, "client_secret": s.instagram_app_secret,
                                     "grant_type": "authorization_code", "redirect_uri": s.instagram_redirect_uri, "code": code})
    body = _raise_for(r)
    if isinstance(body.get("data"), list) and body["data"]:
        body = body["data"][0]
    perms = body.get("permissions", "")
    return {"access_token": body["access_token"], "user_id": str(body.get("user_id", "")),
            "permissions": perms.split(",") if isinstance(perms, str) else list(perms)}


def long_lived(short_token: str, client: httpx.Client) -> dict:
    s = get_settings()
    r = client.get(f"{s.instagram_graph_host}/access_token",
                   params={"grant_type": "ig_exchange_token", "client_secret": s.instagram_app_secret, "access_token": short_token})
    body = _raise_for(r)
    return {"access_token": body["access_token"],
            "expires_at": datetime.now(timezone.utc) + timedelta(seconds=int(body.get("expires_in", 5_184_000)))}


def refresh_long_lived(token: str, client: httpx.Client) -> dict:
    s = get_settings()
    r = client.get(f"{s.instagram_graph_host}/refresh_access_token",
                   params={"grant_type": "ig_refresh_token", "access_token": token})
    body = _raise_for(r)
    return {"access_token": body["access_token"],
            "expires_at": datetime.now(timezone.utc) + timedelta(seconds=int(body.get("expires_in", 5_184_000)))}


# ------------------------------------------------------------------ Graph client
class InstagramClient:
    def __init__(self, token: str, client: httpx.Client | None = None):
        self.token = token
        self.http = client or http_client()
        self.base = get_settings().ig_graph

    def _get(self, path: str, **params) -> dict:
        return _raise_for(self.http.get(f"{self.base}/{path.lstrip('/')}", params={**params, "access_token": self.token}))

    def _post(self, path: str, **data) -> dict:
        data = {k: v for k, v in data.items() if v is not None}
        return _raise_for(self.http.post(f"{self.base}/{path.lstrip('/')}", data={**data, "access_token": self.token}))

    def me(self) -> dict:
        return self._get("me", fields="user_id,username,account_type,followers_count,media_count")

    def publishing_limit(self, ig_id: str) -> dict:
        body = self._get(f"{ig_id}/content_publishing_limit", fields="quota_usage,config")
        row = (body.get("data") or [{}])[0]
        return {"quota_usage": row.get("quota_usage"), "quota_total": (row.get("config") or {}).get("quota_total"),
                "quota_duration": (row.get("config") or {}).get("quota_duration")}

    def create_reel_container(self, ig_id: str, video_url: str, caption: str, share_to_feed: bool = True,
                              cover_url: str | None = None, is_ai_generated: bool = True) -> str:
        body = self._post(f"{ig_id}/media", media_type="REELS", video_url=video_url, caption=caption,
                          share_to_feed="true" if share_to_feed else "false", cover_url=cover_url,
                          is_ai_generated="true" if is_ai_generated else None)
        return str(body["id"])

    def container_status(self, container_id: str) -> dict:
        return self._get(container_id, fields="status_code,status")

    def wait_for_container(self, container_id: str, poll_s: float, timeout_s: float, sleep=time.sleep) -> dict:
        deadline = time.monotonic() + timeout_s
        while True:
            st = self.container_status(container_id)
            code = st.get("status_code")
            if code in ("FINISHED", "PUBLISHED"):
                return st
            if code in ("ERROR", "EXPIRED"):
                raise IGError(f"Container {code}: {st.get('status', '')}", retryable=code == "EXPIRED", payload=st)
            if time.monotonic() > deadline:
                raise IGError("Timed out waiting for Instagram to process the video", retryable=True, payload=st)
            sleep(poll_s)

    def publish(self, ig_id: str, container_id: str) -> str:
        return str(self._post(f"{ig_id}/media_publish", creation_id=container_id)["id"])

    def media(self, media_id: str) -> dict:
        return self._get(media_id, fields="id,permalink,timestamp,media_type")

    def media_insights(self, media_id: str, metrics: list[str]) -> dict:
        """Fetch metrics; if the batch is rejected (e.g. a metric unsupported for this media), fall back one by one."""
        def parse(body: dict) -> dict:
            out = {}
            for row in body.get("data", []):
                if "values" in row and row["values"]:
                    out[row["name"]] = row["values"][-1].get("value")
                elif "total_value" in row:
                    out[row["name"]] = row["total_value"].get("value")
            return out
        try:
            return parse(self._get(f"{media_id}/insights", metric=",".join(metrics)))
        except IGError as e:
            if e.retryable:
                raise
            res = {}
            for m in metrics:
                try:
                    res.update(parse(self._get(f"{media_id}/insights", metric=m)))
                except IGError:
                    res[m] = None
            return res
