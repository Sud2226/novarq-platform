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
        # api.instagram.com/oauth/* uses a flat shape: {"error_type", "code", "error_message"}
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
    q = {"client_id": cfg.app_id, "redirect_uri": redirect_uri or cfg.redirect_uri, "response_type": "code",
         "scope": ",".join(cfg.scopes), "state": state, "force_reauth": "true"}
    return f"{AUTHORIZE_URL}?{urlencode(q)}"


def exchange_code(code: str, client: httpx.Client, cfg=None, redirect_uri: str | None = None) -> dict:
    cfg = _cfg(cfg)
    code = code.split("#")[0]  # Instagram appends '#_' to the redirect
    r = client.post(TOKEN_URL, data={"client_id": cfg.app_id, "client_secret": cfg.app_secret, "grant_type": "authorization_code",
                                     "redirect_uri": redirect_uri or cfg.redirect_uri, "code": code})
    body = _raise_for(r)
    if isinstance(body.get("data"), list) and body["data"]:
        body = body["data"][0]
    perms = body.get("permissions", "")
    return {"access_token": body["access_token"], "user_id": str(body.get("user_id", "")),
            "permissions": [p for p in (perms.split(",") if isinstance(perms, str) else list(perms)) if p]}


def long_lived(short_token: str, client: httpx.Client, cfg=None) -> dict:
    cfg = _cfg(cfg)
    r = client.get(f"{cfg.graph_host}/access_token",
                   params={"grant_type": "ig_exchange_token", "client_secret": cfg.app_secret, "access_token": short_token})
    body = _raise_for(r)
    return {"access_token": body["access_token"],
            "expires_at": datetime.now(timezone.utc) + timedelta(seconds=int(body.get("expires_in", 5_184_000)))}


def refresh_long_lived(token: str, client: httpx.Client, cfg=None) -> dict:
    host = cfg.graph_host if cfg is not None else get_settings().instagram_graph_host
    r = client.get(f"{host}/refresh_access_token", params={"grant_type": "ig_refresh_token", "access_token": token})
    body = _raise_for(r)
    return {"access_token": body["access_token"],
            "expires_at": datetime.now(timezone.utc) + timedelta(seconds=int(body.get("expires_in", 5_184_000)))}


# Phrases Meta uses when the client_id / client_secret themselves are wrong (checked before the code).
_APP_REJECTED = ("invalid platform app", "invalid client id", "invalid client_id", "client secret", "client_secret",
                 "error validating application", "invalid application", "app not found", "invalid app")
# Phrases that mean Meta got past the app check and only refused our deliberately invalid code.
_CODE_REJECTED = ("matching code was not found", "authorization code", "verification code", "code has expired",
                  "code was already used", "invalid code")


def probe_credentials(cfg, client: httpx.Client, redirect_uri: str | None = None) -> dict:
    """Ask Meta's token endpoint about this App ID/Secret using a deliberately invalid code.

    Meta documents no endpoint that verifies an Instagram App Secret on its own, so the outcome is
    reported exactly as strong as Meta's answer:
      rejected       Meta refused the app credentials -> validation failed
      app_recognised Meta accepted the app and refused only the dummy code. The secret is confirmed
                     for certain at the first successful account connection (token exchange).
      error          no usable answer (network, rate limit, unexpected reply)
    """
    try:
        r = client.post(TOKEN_URL, data={"client_id": cfg.app_id, "client_secret": cfg.app_secret, "grant_type": "authorization_code",
                                         "redirect_uri": redirect_uri or cfg.redirect_uri, "code": "time-machine-credential-check"})
    except httpx.HTTPError as e:
        return {"status": "error", "message": f"Couldn't reach Meta ({type(e).__name__}). Check the server's internet access and retry."}
    try:
        body = r.json()
    except ValueError:
        body = {}
    err = body.get("error") if isinstance(body.get("error"), dict) else {}
    msg = str(body.get("error_message") or err.get("message") or body.get("message") or "")
    low = msg.lower()
    if r.status_code == 200 and body.get("access_token"):
        return {"status": "error", "message": "Unexpected: Meta issued a token for a dummy code. Not treating this as validated."}
    if r.status_code == 429:
        return {"status": "error", "message": "Meta is rate-limiting this server's login requests. Wait a few minutes and retry."}
    if any(p in low for p in _APP_REJECTED):
        return {"status": "rejected", "message": f"Meta rejected the app credentials: {msg}. Use the Instagram App ID and Instagram App Secret "
                "from App Dashboard → Instagram → API setup with Instagram login (not the Facebook app ID)."}
    if "redirect" in low and "match" in low:
        return {"status": "app_recognised", "message": f"Meta recognised the App ID but says the redirect URI isn't registered yet: {msg}. "
                "Add the redirect URI below in the Meta dashboard. The App Secret is confirmed at the first successful connection."}
    if any(p in low for p in _CODE_REJECTED):
        return {"status": "app_recognised", "message": "Meta accepted the App ID and refused only the test code. The App Secret is confirmed "
                "for certain at the first successful account connection."}
    return {"status": "error", "message": f"Meta's reply didn't confirm or reject the credentials (HTTP {r.status_code}{': ' + msg if msg else ''})."}


# ------------------------------------------------------------------ Graph client
PROFILE_FIELDS = "id,user_id,username,name,account_type,profile_picture_url,followers_count,media_count"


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

    def me(self) -> dict:
        return self._get("me", fields=PROFILE_FIELDS)

    def account_insights_probe(self, ig_id: str) -> dict:
        """Smallest account-level insights read; succeeds only with instagram_business_manage_insights."""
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
