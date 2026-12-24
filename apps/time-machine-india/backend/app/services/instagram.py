"""Instagram API with Unified Login (graph.facebook.com) — OAuth + publishing + insights.

Login uses Facebook Login for Business: the permissions and token type come from a login configuration
(`config_id`) created in App Dashboard → API setup with Unified login, not from a `scope` list. It returns
one Business Integration System User token covering every Instagram account the person shares.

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

AUTHORIZE_URL = "https://www.facebook.com/dialog/oauth"
RETRYABLE_CODES = {1, 2, 4, 17, 32, 341, 613, 80002}
RATE_LIMIT_SUBCODES = {2207042}


class IGError(RuntimeError):
    def __init__(self, message: str, status: int | None = None, code: int | None = None,
                 subcode: int | None = None, retryable: bool = False, payload: dict | None = None):
        super().__init__(message)
        self.status, self.code, self.subcode, self.retryable, self.payload = status, code, subcode, retryable, payload or {}


def is_token_error(e: IGError) -> bool:
    """Meta says the access token itself is invalid/expired/revoked -> the account must be reauthorised."""
    return e.code in (190, 102, 463, 467) or (e.payload.get("error", {}) or {}).get("type") == "OAuthAccessTokenException"


def is_permission_error(e: IGError) -> bool:
    """Meta refused the call because a permission wasn't granted to this token/app."""
    return e.code == 10 or (e.code is not None and 200 <= e.code < 300) or "permission" in str(e).lower()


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
    if not isinstance(err, dict):
        err = {"message": str(err)}
    if not err and isinstance(body, dict) and (body.get("error_message") or body.get("error_type")):
        # flat error shape: {"error_type", "code", "error_message"}
        err = {"message": body.get("error_message") or body.get("error_type"), "type": body.get("error_type"), "code": body.get("code")}
    code, sub = err.get("code"), err.get("error_subcode")
    retryable = r.status_code >= 500 or bool(err.get("is_transient")) or code in RETRYABLE_CODES or sub in RATE_LIMIT_SUBCODES
    msg = err.get("error_user_msg") or err.get("message") or f"HTTP {r.status_code}"
    raise IGError(f"Instagram API error: {msg}", r.status_code, code, sub, retryable, body)


# ------------------------------------------------------------------ OAuth
def _cfg(cfg):
    if cfg is None:
        from .ig_config import resolve
        cfg = resolve()
    return cfg


def authorize_url(state: str, cfg=None, redirect_uri: str | None = None) -> str:
    cfg = _cfg(cfg)
    if not cfg.credentials_complete:
        raise IGError("The Meta App ID / App Secret are not configured")
    if not cfg.config_id:
        raise IGError("The login Configuration ID is not configured")
    q = {"client_id": cfg.app_id, "config_id": cfg.config_id, "redirect_uri": redirect_uri or cfg.redirect_uri,
         "response_type": "code", "state": state}
    return f"{AUTHORIZE_URL}?{urlencode(q)}"


def _expiry(body: dict) -> datetime | None:
    """Unified Login configurations can issue tokens that never expire: no (or zero) expires_in means None."""
    secs = int(body.get("expires_in") or 0)
    return datetime.now(timezone.utc) + timedelta(seconds=secs) if secs > 0 else None


def exchange_code(code: str, client: httpx.Client, cfg=None, redirect_uri: str | None = None) -> dict:
    """code -> Business Integration System User token. redirect_uri must equal the one that started the login."""
    cfg = _cfg(cfg)
    body = _raise_for(client.get(f"{cfg.graph_base}/oauth/access_token", params={
        "client_id": cfg.app_id, "client_secret": cfg.app_secret,
        "redirect_uri": redirect_uri or cfg.redirect_uri, "code": code.split("#")[0]}))
    return {"access_token": body["access_token"], "expires_at": _expiry(body)}


def token_info(token: str, client: httpx.Client, cfg=None) -> dict:
    """What Meta says about a token: the permissions it really carries and when it expires (None = never)."""
    cfg = _cfg(cfg)
    data = _raise_for(client.get(f"{cfg.graph_base}/debug_token", params={
        "input_token": token, "access_token": f"{cfg.app_id}|{cfg.app_secret}"})).get("data") or {}
    exp = int(data.get("expires_at") or 0)
    return {"scopes": list(data.get("scopes") or []),
            "expires_at": datetime.fromtimestamp(exp, timezone.utc) if exp > 0 else None}


def refresh_long_lived(token: str, client: httpx.Client, cfg=None) -> dict:
    """Renew an expiring (60-day) system-user token. Never needed for tokens without an expiry date."""
    cfg = _cfg(cfg)
    body = _raise_for(client.get(f"{cfg.graph_base}/oauth/access_token", params={
        "grant_type": "fb_exchange_token", "client_id": cfg.app_id, "client_secret": cfg.app_secret,
        "set_token_expires_in_60_days": "true", "fb_exchange_token": token}))
    return {"access_token": body["access_token"],
            "expires_at": _expiry(body) or datetime.now(timezone.utc) + timedelta(days=60)}


# Phrases Meta uses when the client_id / client_secret themselves are wrong.
_APP_REJECTED = ("invalid client id", "invalid client_id", "client secret", "client_secret",
                 "error validating application", "invalid application", "app not found", "invalid app")


def probe_credentials(cfg, client: httpx.Client) -> dict:
    """Check the App ID + App Secret by requesting an app access token, which Meta issues only for a correct pair.

      verified   Meta accepted this exact pair (the returned app token is discarded)
      rejected   Meta refused the credentials
      error      no usable answer (network, rate limit, unexpected reply)
    """
    try:
        r = client.get(f"{cfg.graph_base}/oauth/access_token", params={
            "client_id": cfg.app_id, "client_secret": cfg.app_secret, "grant_type": "client_credentials"})
    except httpx.HTTPError as e:
        return {"status": "error", "message": f"Couldn't reach Meta ({type(e).__name__}). Check the server's internet access and retry."}
    try:
        body = r.json()
    except ValueError:
        body = {}
    body = body if isinstance(body, dict) else {}
    if r.status_code == 200 and body.get("access_token"):
        return {"status": "verified", "message": "Meta accepted this App ID and App Secret."}
    err = body.get("error") if isinstance(body.get("error"), dict) else {}
    msg = str(err.get("message") or body.get("error_message") or body.get("message") or "")
    if r.status_code == 429:
        return {"status": "error", "message": "Meta is rate-limiting this server's login requests. Wait a few minutes and retry."}
    if any(p in msg.lower() for p in _APP_REJECTED):
        return {"status": "rejected", "message": f"Meta rejected the app credentials: {msg} Use the App ID and App Secret from "
                "App Dashboard → App settings → Basic (not the separate Instagram app ID and secret)."}
    return {"status": "error", "message": f"Meta's reply didn't confirm or reject the credentials (HTTP {r.status_code}{': ' + msg if msg else ''})."}


# ------------------------------------------------------------------ Graph client
PROFILE_FIELDS = "id,username,name,profile_picture_url,followers_count,media_count"


class InstagramClient:
    def __init__(self, token: str, client: httpx.Client | None = None, base: str | None = None):
        self.token = token
        self.http = client or http_client()
        self.base = base or _cfg(None).graph_base

    def _get(self, path: str, **params) -> dict:
        return _raise_for(self.http.get(f"{self.base}/{path.lstrip('/')}", params={**params, "access_token": self.token}))

    def _post(self, path: str, **data) -> dict:
        data = {k: v for k, v in data.items() if v is not None}
        return _raise_for(self.http.post(f"{self.base}/{path.lstrip('/')}", data={**data, "access_token": self.token}))

    def assigned_accounts(self) -> list[dict]:
        """Instagram professional accounts shared with this token: [{"id", "username"}, ...]."""
        body = self._get("me/assigned_instagram_accounts", fields="id,username", limit=100)
        return [a for a in body.get("data") or [] if a.get("id")]

    def profile(self, ig_id: str) -> dict:
        return self._get(ig_id, fields=PROFILE_FIELDS)

    def account_insights_probe(self, ig_id: str) -> dict:
        """Smallest account-level insights read; succeeds only with instagram_manage_insights."""
        return self._get(f"{ig_id}/insights", metric="reach", period="day")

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
