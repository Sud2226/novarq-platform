"""Settings → Integrations → Instagram: config storage, precedence, validation, OAuth, multi-account, test connection."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from sqlalchemy import create_engine, inspect, select, text

from app import storage
from app.config import get_settings
from app.db import session_scope
from app.models import InstagramAccount, IntegrationSetting, PublishJob, PublishStatus
from app.security import decrypt_token, encrypt_token
from app.services import instagram as ig
from tests.helpers import FakeGraph, approve, make_rendered_reel

SECRET = "0123456789abcdef0123456789abcdef"
CONFIG_ID = "555566667777"
ID_A, ID_B = "17841499990000001", "17841499990000002"
PROFILES = {
    ID_A: {"id": ID_A, "username": "tmi_mumbai", "name": "TMI Mumbai",
           "profile_picture_url": "https://cdn.example.com/a.jpg", "followers_count": 10, "media_count": 2},
    ID_B: {"id": ID_B, "username": "tmi_india", "name": "TMI India", "followers_count": 20, "media_count": 5},
}
SHARED = {"TOK-A": [ID_A], "TOK-B": [ID_B], "TOK-AB": [ID_A, ID_B], "TOK-NONE": []}
ALL_SCOPES = ["instagram_basic", "instagram_content_publish", "instagram_manage_insights"]


class MetaFake(FakeGraph):
    """Unified Login + Graph fake: per-login tokens, a credential check reply and the media/health endpoints."""

    def __init__(self, probe_reply=(200, {"access_token": "987654321012345|APPTOKEN", "token_type": "bearer"}),
                 next_user="A", insights_error=None, publish_limit_error=None, me_error=None, expires_at=0, **kw):
        self.expires_at = expires_at
        super().__init__(**kw)
        self.probe_reply, self.next_user = probe_reply, next_user
        self.insights_error, self.publish_limit_error, self.me_error = insights_error, publish_limit_error, me_error

    def handler(self, request: httpx.Request) -> httpx.Response:
        path, host = request.url.path, request.url.host
        params = dict(request.url.params)
        if request.method == "POST":
            params.update({k: v[0] for k, v in parse_qs(request.content.decode()).items()})
        self.calls.append((request.method, f"{host}{path}", params))
        if path == "/api/health":
            return httpx.Response(200, json={"ok": True})
        if host == "cdn.example.com" and path.startswith("/media/"):
            f = storage.local_path(path[len("/media/"):])
            return httpx.Response(200, text=f.read_text()) if f.exists() else httpx.Response(404)
        if path.endswith("/oauth/access_token"):
            if params.get("grant_type") == "client_credentials":
                return httpx.Response(self.probe_reply[0], json=self.probe_reply[1])
            if params.get("client_secret") != self.expected_secret:
                return httpx.Response(400, json={"error": {"message": "Error validating client secret.", "type": "OAuthException", "code": 1}})
            if params.get("grant_type") == "fb_exchange_token":
                return httpx.Response(200, json={"access_token": "TOK-B", "expires_in": 5183944})
            return httpx.Response(200, json={"access_token": f"TOK-{self.next_user}", "token_type": "bearer"})
        if path.endswith("/debug_token"):
            return httpx.Response(200, json={"data": {"is_valid": True, "expires_at": self.expires_at, "scopes": ALL_SCOPES}})
        tok = params.get("access_token", "")
        if tok not in SHARED:
            return httpx.Response(400, json={"error": {"message": "Error validating access token: session invalid", "type": "OAuthException", "code": 190}})
        if path.endswith("/me/assigned_instagram_accounts"):
            if self.me_error:
                return httpx.Response(400, json={"error": self.me_error})
            return httpx.Response(200, json={"data": [{"id": i, "username": PROFILES[i]["username"]} for i in SHARED[tok]]})
        if path.rsplit("/", 1)[-1] in SHARED[tok]:
            return httpx.Response(200, json=PROFILES[path.rsplit("/", 1)[-1]])
        if path.endswith("/content_publishing_limit"):
            if self.publish_limit_error:
                return httpx.Response(403, json={"error": self.publish_limit_error})
            return httpx.Response(200, json={"data": [{"quota_usage": 1, "config": {"quota_total": 100, "quota_duration": 86400}}]})
        if path.endswith("/insights"):
            if self.insights_error:
                return httpx.Response(403, json={"error": self.insights_error})
            return httpx.Response(200, json={"data": [{"name": "reach", "period": "day", "values": [{"value": 3}]}]})
        return httpx.Response(404, json={"error": {"message": f"unmocked {request.method} {path}"}})

    expected_secret = SECRET


@pytest.fixture(autouse=True)
def clean_integration():
    """Each test starts with no integration row and only its own accounts active (others restored afterwards)."""
    with session_scope() as s:
        parked = [a.id for a in s.scalars(select(InstagramAccount).where(InstagramAccount.active.is_(True)))]
        for a in s.scalars(select(InstagramAccount).where(InstagramAccount.id.in_(parked))):
            a.active = False
    yield
    with session_scope() as s:
        for a in s.scalars(select(InstagramAccount).where(InstagramAccount.id.in_(parked))):
            a.active = True
    with session_scope() as s:
        r = s.get(IntegrationSetting, "instagram")
        if r:
            s.delete(r)
        for a in s.scalars(select(InstagramAccount).where(InstagramAccount.ig_user_id.like("178414999900000%"))):
            for pj in s.scalars(select(PublishJob).where(PublishJob.account_id == a.id)):
                s.delete(pj)
            s.delete(a)
        s.flush()
        from app.services.ig_integration import ensure_default
        ensure_default(s)


def save_db_creds(client, **extra):
    r = client.put("/api/integrations/instagram/config", json={"app_id": "987654321012345", "app_secret": SECRET, "config_id": CONFIG_ID, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def connect(client, g: MetaFake, user="A", account_id=None):
    g.next_user = user
    q = f"?account_id={account_id}" if account_id else ""
    url = client.get(f"/api/instagram/connect{q}").json()["url"]
    state = parse_qs(urlparse(url).query)["state"][0]
    return client.get("/api/instagram/callback", params={"code": "CODE#_", "state": state}, follow_redirects=False), url


# ------------------------------------------------------------------ config + precedence
def test_env_credentials_keep_working_and_secret_never_returned(client):
    cfg = client.get("/api/integrations/instagram/config").json()
    assert cfg["source"] == "environment" and cfg["app_id"] == "123456"
    assert cfg["app_secret_configured"] is True and "app-secret" not in str(cfg)
    assert cfg["redirect_uri"].endswith("/api/instagram/callback")
    assert [s["scope"] for s in cfg["scopes"]] == ["instagram_basic", "instagram_content_publish",
                                                   "instagram_manage_insights"]


def test_database_credentials_override_env_only_as_a_pair_and_are_encrypted(client):
    r = client.put("/api/integrations/instagram/config", json={"app_id": "987654321012345"})
    assert r.status_code == 422 and "App Secret" in r.json()["detail"]
    cfg = save_db_creds(client)
    assert cfg["source"] == "database" and cfg["db_overrides_env"] is True
    assert SECRET not in str(cfg) and cfg["app_secret_masked"].endswith(SECRET[-4:])
    for path in ("/api/integrations/instagram/config", "/api/integrations/instagram/status", "/api/instagram/accounts", "/api/system/providers"):
        assert SECRET not in client.get(path).text
    with session_scope() as s:
        row = s.get(IntegrationSetting, "instagram")
        assert row.app_secret_enc and SECRET not in row.app_secret_enc and decrypt_token(row.app_secret_enc) == SECRET
    # Updating other fields keeps the stored secret
    cfg = client.put("/api/integrations/instagram/config", json={"api_version": "v26.0"}).json()
    assert cfg["source"] == "database" and cfg["app_secret_configured"]
    # Revert to the environment
    cfg = client.put("/api/integrations/instagram/config", json={"clear_credentials": True}).json()
    assert cfg["source"] == "environment" and cfg["app_id"] == "123456"


@pytest.mark.parametrize("body,needle", [
    ({"app_id": "abc", "app_secret": SECRET}, "number"),
    ({"app_id": "987654321012345", "app_secret": "short"}, "32 characters"),
    ({"app_id": "987654321012345", "app_secret": "EAAB" + "x" * 300}, "access token"),
    ({"app_id": "987654321012345", "app_secret": "g" * 32}, "0–9 and a–f"),
    ({"api_version": "26"}, "v26.0"),
    ({"public_base_url": "http://srv2290730.hstgr.cloud"}, "https"),
    ({"public_base_url": "https://srv2290730.hstgr.cloud/somewhere"}, "domain"),
])
def test_config_validation_messages(client, body, needle):
    r = client.put("/api/integrations/instagram/config", json=body)
    assert r.status_code == 422 and needle in r.json()["detail"]
    if body.get("app_secret"):
        assert body["app_secret"] not in r.text  # a mistyped secret is never echoed back


def test_schema_errors_are_readable_and_do_not_echo_input(client):
    r = client.put("/api/integrations/instagram/config", json={"app_id": "1" * 60})
    assert r.status_code == 422 and isinstance(r.json()["detail"], str) and "1" * 60 not in r.text


def test_domain_edit_regenerates_redirect_uri(client):
    p = client.get("/api/integrations/instagram/redirect-uri", params={"domain": "srv2290730.hstgr.cloud"}).json()
    assert p["redirect_uri"] == "https://srv2290730.hstgr.cloud/api/instagram/callback"
    cfg = client.put("/api/integrations/instagram/config", json={"public_base_url": "https://srv2290730.hstgr.cloud/"}).json()
    assert cfg["redirect_uri"] == "https://srv2290730.hstgr.cloud/api/instagram/callback" and cfg["public_base_url_source"] == "database"
    url = client.get("/api/instagram/connect").json()["url"]
    assert parse_qs(urlparse(url).query)["redirect_uri"] == ["https://srv2290730.hstgr.cloud/api/instagram/callback"]


def test_integration_settings_require_the_admin_token(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "studio_api_token", "admin-token-123")
    assert client.get("/api/integrations/instagram/config").status_code == 401
    assert client.put("/api/integrations/instagram/config", json={"api_version": "v26.0"}).status_code == 401
    assert client.post("/api/integrations/instagram/validate").status_code == 401
    ok = client.get("/api/integrations/instagram/config", headers={"Authorization": "Bearer admin-token-123"})
    assert ok.status_code == 200


# ------------------------------------------------------------------ validation + statuses
def test_validate_verified_then_rejected(client, monkeypatch):
    save_db_creds(client)
    assert client.get("/api/integrations/instagram/status").json()["status"] == "credentials_saved"
    g = MetaFake()
    monkeypatch.setattr(ig, "http_client", g.client)
    res = client.post("/api/integrations/instagram/validate").json()
    assert res["result"]["status"] == "verified" and "APPTOKEN" not in str(res)
    assert client.get("/api/integrations/instagram/status").json()["status"] == "awaiting_authorization"
    g.probe_reply = (400, {"error": {"message": "Error validating client secret.", "type": "OAuthException", "code": 1}})
    res = client.post("/api/integrations/instagram/validate").json()
    assert res["result"]["status"] == "rejected"
    st = client.get("/api/integrations/instagram/status").json()
    assert st["status"] == "validation_failed" and "Error validating client secret" in st["detail"]
    # A new secret resets the old verdict
    client.put("/api/integrations/instagram/config", json={"app_secret": "f" * 32})
    assert client.get("/api/integrations/instagram/status").json()["status"] == "credentials_saved"


def test_unclear_meta_reply_is_not_reported_as_success(client, monkeypatch):
    save_db_creds(client)
    monkeypatch.setattr(ig, "http_client", MetaFake(probe_reply=(500, {"message": "oops"})).client)
    res = client.post("/api/integrations/instagram/validate").json()
    assert res["result"]["status"] == "error"
    assert client.get("/api/integrations/instagram/status").json()["status"] == "credentials_saved"


def test_not_configured_and_incomplete(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "instagram_app_id", "")
    monkeypatch.setattr(get_settings(), "instagram_app_secret", "")
    assert client.get("/api/integrations/instagram/status").json()["status"] == "not_configured"
    assert client.get("/api/instagram/connect").status_code == 409
    monkeypatch.setattr(get_settings(), "instagram_app_id", "123456")
    st = client.get("/api/integrations/instagram/status").json()
    assert st["status"] == "configuration_incomplete" and "App Secret" in st["detail"]


# ------------------------------------------------------------------ OAuth, multi-account
def test_oauth_with_db_credentials_multi_account_default_and_reauth(client, monkeypatch):
    save_db_creds(client, public_base_url="https://srv2290730.hstgr.cloud")
    g = MetaFake()
    monkeypatch.setattr(ig, "http_client", g.client)
    r, url = connect(client, g, "A")
    assert r.status_code == 303 and r.headers["location"].startswith("https://srv2290730.hstgr.cloud/settings/integrations/instagram?connected=tmi_mumbai")
    assert parse_qs(urlparse(url).query)["client_id"] == ["987654321012345"]
    exch = next(c for c in g.calls if c[1].endswith("/oauth/access_token") and c[2].get("code") == "CODE")
    assert exch[2]["client_secret"] == SECRET and exch[2]["redirect_uri"] == "https://srv2290730.hstgr.cloud/api/instagram/callback"
    st = client.get("/api/integrations/instagram/status").json()
    assert st["validation"]["status"] == "verified" and st["validation"]["secret_verified_at"]
    r, _ = connect(client, g, "B")
    st = client.get("/api/integrations/instagram/status").json()
    mine = {a["username"]: a for a in st["accounts"] if a["ig_user_id"].startswith("178414999900000")}
    assert set(mine) == {"tmi_mumbai", "tmi_india"}
    a, b = mine["tmi_mumbai"], mine["tmi_india"]
    assert a["profile_picture_url"] == "https://cdn.example.com/a.jpg" and a["token_expires_at"] is None
    assert {p["scope"]: p["status"] for p in a["permissions"]}["instagram_content_publish"] == "granted"
    with session_scope() as s:
        tok = s.get(InstagramAccount, b["id"]).access_token_enc
        assert "TOK-B" not in tok and decrypt_token(tok) == "TOK-B"  # token stored against the right account
    # default account switch
    assert client.post("/api/integrations/instagram/default", json={"account_id": b["id"]}).json()["is_default"] is True
    defaults = [x for x in client.get("/api/integrations/instagram/status").json()["accounts"] if x["is_default"]]
    assert [x["id"] for x in defaults] == [b["id"]]
    # Reauthorize A but sign in as B -> warning, A untouched
    r, _ = connect(client, g, "B", account_id=a["id"])
    assert "warning=" in r.headers["location"] and "not+%40tmi_mumbai" in r.headers["location"]


def test_callback_rejects_bad_replayed_or_stale_state(client, monkeypatch):
    save_db_creds(client)
    g = MetaFake()
    monkeypatch.setattr(ig, "http_client", g.client)
    bad = client.get("/api/instagram/callback", params={"code": "CODE", "state": "forged"}, follow_redirects=False)
    assert "error=" in bad.headers["location"] and "state" in bad.headers["location"]
    r, url = connect(client, g, "A")
    state = parse_qs(urlparse(url).query)["state"][0]
    replay = client.get("/api/instagram/callback", params={"code": "CODE", "state": state}, follow_redirects=False)
    assert "error=" in replay.headers["location"]
    # user cancels at Instagram: state is consumed, error shown
    url = client.get("/api/instagram/connect").json()["url"]
    state = parse_qs(urlparse(url).query)["state"][0]
    denied = client.get("/api/instagram/callback", params={"error": "access_denied", "error_description": "The user denied your request", "state": state},
                        follow_redirects=False)
    assert "denied" in denied.headers["location"]


def test_wrong_secret_fails_at_exchange_and_saves_nothing(client, monkeypatch):
    client.put("/api/integrations/instagram/config", json={"app_id": "987654321012345", "app_secret": "f" * 32, "config_id": CONFIG_ID})
    g = MetaFake()
    monkeypatch.setattr(ig, "http_client", g.client)
    r, _ = connect(client, g, "A")
    assert "error=" in r.headers["location"] and "client+secret" in r.headers["location"]
    with session_scope() as s:
        assert s.scalar(select(InstagramAccount).where(InstagramAccount.ig_user_id == "17841499990000001")) is None
    assert client.get("/api/integrations/instagram/status").json()["validation"]["status"] != "verified"


def test_disconnect_cancels_scheduled_posts_and_moves_default(client, monkeypatch):
    save_db_creds(client)
    g = MetaFake()
    monkeypatch.setattr(ig, "http_client", g.client)
    connect(client, g, "A")
    connect(client, g, "B")
    accts = {a["username"]: a for a in client.get("/api/integrations/instagram/status").json()["accounts"]}
    a = accts["tmi_mumbai"]
    client.post("/api/integrations/instagram/default", json={"account_id": a["id"]})
    rid = make_rendered_reel()
    approve(rid)
    tomorrow = (datetime.now(timezone.utc) + timedelta(days=3)).strftime("%Y-%m-%d")
    pj = client.post(f"/api/reels/{rid}/schedule", json={"date": tomorrow, "time": "19:30"}).json()  # no account_id -> default
    assert pj["account_id"] == a["id"]
    out = client.post("/api/integrations/instagram/disconnect", json={"account_id": a["id"]}).json()
    assert out["status"] == "disconnected"
    with session_scope() as s:
        assert s.get(PublishJob, pj["id"]).status == PublishStatus.cancelled.value
        assert s.get(InstagramAccount, a["id"]).access_token_enc == ""
    defaults = [x["username"] for x in client.get("/api/integrations/instagram/status").json()["accounts"] if x["is_default"]]
    assert defaults and defaults[0] != "tmi_mumbai"


def test_configuration_id_is_required_parsed_and_tied_to_its_app(client, monkeypatch):
    base = "/api/integrations/instagram"
    client.put(f"{base}/config", json={"app_id": "987654321012345", "app_secret": SECRET})
    st = client.get(f"{base}/status").json()  # the environment's configuration is not mixed with a database app
    assert st["status"] == "configuration_incomplete" and "Configuration ID" in st["detail"]
    assert client.get("/api/instagram/connect").status_code == 409
    login_url = f"https://www.facebook.com/dialog/oauth?client_id=1&config_id={CONFIG_ID}&response_type=code"
    assert client.put(f"{base}/config", json={"config_id": login_url}).json()["config_id"] == CONFIG_ID
    bad = client.put(f"{base}/config", json={"config_id": "not-a-number"})
    assert bad.status_code == 422 and "Configuration ID" in bad.json()["detail"]
    assert client.put(f"{base}/config", json={"app_id": "222222222222222", "app_secret": SECRET}).json()["config_id"] == ""


def test_one_login_connects_every_shared_account(client, monkeypatch):
    save_db_creds(client)
    g = MetaFake()
    monkeypatch.setattr(ig, "http_client", g.client)
    r, url = connect(client, g, "AB")
    q = parse_qs(urlparse(url).query)
    assert url.startswith("https://www.facebook.com/dialog/oauth?") and q["config_id"] == [CONFIG_ID] and "scope" not in q
    assert "tmi_mumbai" in r.headers["location"] and "tmi_india" in r.headers["location"]
    with session_scope() as s:
        for i in (ID_A, ID_B):
            a = s.scalar(select(InstagramAccount).where(InstagramAccount.ig_user_id == i))
            assert a.active and decrypt_token(a.access_token_enc) == "TOK-AB"
    r, _ = connect(client, g, "NONE")
    assert "error=" in r.headers["location"] and "No+Instagram+account" in r.headers["location"]


def test_expiring_token_is_renewed_and_old_settings_are_mapped(client, monkeypatch):
    from app.services import scheduler
    from app.services.ig_config import resolve

    monkeypatch.setattr(get_settings(), "instagram_scopes", "instagram_business_basic,instagram_business_content_publish")
    monkeypatch.setattr(get_settings(), "instagram_graph_host", "https://graph.instagram.com")
    save_db_creds(client)
    cfg = resolve()
    assert cfg.graph_host == "https://graph.facebook.com" and cfg.scopes == ["instagram_basic", "instagram_content_publish"]
    g = MetaFake(expires_at=int((datetime.now(timezone.utc) + timedelta(days=5)).timestamp()))
    monkeypatch.setattr(ig, "http_client", g.client)
    connect(client, g, "B")
    with session_scope() as s:
        a = s.scalar(select(InstagramAccount).where(InstagramAccount.ig_user_id == ID_B))
        a.token_refreshed_at = datetime.now(timezone.utc) - timedelta(days=3)
    assert scheduler.refresh_tokens() == 1
    call = next(c for c in g.calls if c[2].get("grant_type") == "fb_exchange_token")
    assert call[1].startswith("graph.facebook.com/") and call[2]["set_token_expires_in_60_days"] == "true"
    with session_scope() as s:
        a = s.scalar(select(InstagramAccount).where(InstagramAccount.ig_user_id == ID_B))
        assert (a.token_expires_at.replace(tzinfo=timezone.utc) - datetime.now(timezone.utc)).days >= 58


# ------------------------------------------------------------------ test connection
def _connected(client, monkeypatch, **fake_kw):
    save_db_creds(client)
    g = MetaFake(**fake_kw)
    monkeypatch.setattr(ig, "http_client", g.client)
    connect(client, g, "A")
    a = next(x for x in client.get("/api/integrations/instagram/status").json()["accounts"] if x["username"] == "tmi_mumbai")
    client.post("/api/integrations/instagram/default", json={"account_id": a["id"]})
    return g, a


def test_test_connection_all_green(client, monkeypatch):
    g, a = _connected(client, monkeypatch)
    res = client.post("/api/integrations/instagram/test", json={"account_id": a["id"]}).json()
    by = {c["id"]: c for c in res["checks"]}
    assert res["ok"] is True, res["checks"]
    assert by["credentials"]["status"] == "pass" and by["token"]["status"] == "pass"
    assert by["perm_publish"]["status"] == "pass" and "1 of 100" in by["perm_publish"]["detail"]
    assert by["perm_insights"]["status"] == "pass" and by["media_url"]["status"] == "pass" and by["domain"]["status"] == "pass"
    perms = {p["scope"]: p["status"] for p in res["account"]["permissions"]}
    assert set(perms.values()) == {"verified"}
    assert client.get("/api/integrations/instagram/status").json()["status"] == "connected"


def test_domain_check_works_behind_the_platform_sign_in():
    from app.services.ig_config import resolve
    from app.services.ig_integration import _domain_check

    def gateway(callback):
        return httpx.Client(transport=httpx.MockTransport(
            lambda req: callback if req.url.path.endswith("/api/instagram/callback") else httpx.Response(401, json={"detail": "Not signed in"})))

    ok = httpx.Response(303, headers={"location": "https://x.example/timemachine/settings/integrations/instagram?error=state"})
    assert _domain_check(resolve(), gateway(ok))["status"] == "pass"
    assert _domain_check(resolve(), gateway(httpx.Response(404)))["status"] == "fail"


def test_revoked_token_is_reported_and_blocks_publishing(client, monkeypatch):
    g, a = _connected(client, monkeypatch)
    g.me_error = {"message": "Error validating access token: The user has not authorized application", "type": "OAuthException", "code": 190}
    res = client.post("/api/integrations/instagram/test", json={"account_id": a["id"]}).json()
    assert res["ok"] is False and {c["id"]: c["status"] for c in res["checks"]}["token"] == "fail"
    st = client.get("/api/integrations/instagram/status").json()
    assert st["status"] == "reauthorization_required"
    # publisher refuses to use it
    from app.services.publisher import publish
    rid = make_rendered_reel()
    approve(rid)
    with session_scope() as s:
        from app.models import Approval
        appr = s.scalars(select(Approval).where(Approval.reel_id == rid)).first()
        pj = PublishJob(reel_id=rid, account_id=a["id"], approval_id=appr.id, scheduled_at=datetime.now(timezone.utc),
                        status=PublishStatus.publishing.value)
        s.add(pj)
        s.flush()
        pj_id = pj.id
    publish(None, rid, pj_id)
    with session_scope() as s:
        pj = s.get(PublishJob, pj_id)
        assert pj.status == PublishStatus.failed.value and "Reauthorize" in pj.last_error
    # Reconnecting clears it
    g.me_error = None
    connect(client, g, "A")
    assert client.get("/api/integrations/instagram/status").json()["status"] == "connected"


def test_missing_publish_permission_fails_the_test(client, monkeypatch):
    g, a = _connected(client, monkeypatch, publish_limit_error={"message": "(#10) Application does not have permission for this action", "code": 10})
    res = client.post("/api/integrations/instagram/test", json={"account_id": a["id"]}).json()
    by = {c["id"]: c for c in res["checks"]}
    assert res["ok"] is False and by["perm_publish"]["status"] == "fail"
    perms = {p["scope"]: p["status"] for p in res["account"]["permissions"]}
    assert perms["instagram_content_publish"] == "missing" and perms["instagram_basic"] == "verified"
    assert client.get("/api/integrations/instagram/status").json()["status"] == "integration_error"


def test_expired_token_status(client, monkeypatch):
    g, a = _connected(client, monkeypatch)
    with session_scope() as s:
        s.get(InstagramAccount, a["id"]).token_expires_at = datetime.now(timezone.utc) - timedelta(days=1)
    st = client.get("/api/integrations/instagram/status").json()
    assert st["status"] == "token_expired"
    res = client.post("/api/integrations/instagram/test", json={"account_id": a["id"]}).json()
    assert res["ok"] is False and "Expired" in {c["id"]: c for c in res["checks"]}["token"]["detail"]


def test_publishing_uses_database_api_version(client, monkeypatch):
    save_db_creds(client, api_version="v25.0")
    g, a = _connected(client, monkeypatch)
    client.post("/api/integrations/instagram/test", json={"account_id": a["id"]})
    graph = [c[1] for c in g.calls if c[1].startswith("graph.facebook.com/v")]
    assert graph and all(p.startswith("graph.facebook.com/v25.0/") for p in graph)


# ------------------------------------------------------------------ migration, rotation, logs
def test_migration_upgrades_an_old_schema_without_losing_rows(tmp_path):
    from app import migrations

    eng = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with eng.begin() as c:
        c.execute(text("CREATE TABLE instagram_accounts (id INTEGER PRIMARY KEY, ig_user_id VARCHAR(64) UNIQUE, username VARCHAR(120), "
                       "account_type VARCHAR(40), access_token_enc TEXT, token_expires_at TIMESTAMP, token_refreshed_at TIMESTAMP, "
                       "scopes JSON, followers_count INTEGER, active BOOLEAN, connected_at TIMESTAMP)"))
        c.execute(text("CREATE TABLE oauth_states (state VARCHAR(80) PRIMARY KEY, created_at TIMESTAMP, used BOOLEAN)"))
        c.execute(text("INSERT INTO instagram_accounts (id, ig_user_id, username, access_token_enc, scopes, active) "
                       "VALUES (7, '1784', 'legacy', 'enc', '[]', 1)"))
    assert migrations.run(eng) == [1, 2, 3, 4, 5, 6]
    assert migrations.run(eng) == []  # idempotent
    cols = {c["name"] for c in inspect(eng).get_columns("instagram_accounts")}
    assert {"is_default", "profile_picture_url", "reauth_required", "permission_checks", "app_id"} <= cols
    with eng.begin() as c:
        row = c.execute(text("SELECT username, access_token_enc, is_default FROM instagram_accounts WHERE id = 7")).one()
    assert row[0] == "legacy" and row[1] == "enc" and bool(row[2]) is True


def test_key_rotation_reencrypts_stored_secrets(monkeypatch):
    from app.security import rotate_secrets

    old = get_settings().app_secret_key
    with session_scope() as s:
        s.add(IntegrationSetting(provider="instagram", app_id="1234567", app_secret_enc=encrypt_token(SECRET)))
    monkeypatch.setattr(get_settings(), "app_secret_key", "a-brand-new-key-0001")
    monkeypatch.setattr(get_settings(), "app_secret_key_previous", old)
    assert rotate_secrets() >= 1
    monkeypatch.setattr(get_settings(), "app_secret_key_previous", "")
    with session_scope() as s:
        assert decrypt_token(s.get(IntegrationSetting, "instagram").app_secret_enc) == SECRET
        for a in s.scalars(select(InstagramAccount).where(InstagramAccount.access_token_enc != "")):
            decrypt_token(a.access_token_enc)  # every token readable with the new key alone
    monkeypatch.setattr(get_settings(), "app_secret_key_previous", "a-brand-new-key-0001")
    monkeypatch.setattr(get_settings(), "app_secret_key", old)
    rotate_secrets()  # put the test DB back under the original key


def test_logs_redact_tokens_secrets_and_oauth_codes(caplog):
    from app import logsafe

    logsafe.register_secret(SECRET)
    f = logsafe.RedactFilter()
    rec = logging.LogRecord("httpx", logging.INFO, __file__, 1,
                            "HTTP Request: GET https://graph.instagram.com/v26.0/me?fields=x&access_token=IGAAT0ken12345678901234567890 %s", (SECRET,), None)
    f.filter(rec)
    msg = rec.getMessage()
    assert "IGAAT0ken" not in msg and SECRET not in msg and "access_token=[REDACTED]" in msg
    acc = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1, '%s - "%s %s HTTP/%s" %d',
                            ("1.2.3.4:5", "GET", "/api/instagram/callback?code=AQBsecret&state=xyz", "1.1", 303), None)
    f.filter(acc)
    assert isinstance(acc.args, tuple) and len(acc.args) == 5
    assert "AQBsecret" not in acc.getMessage() and "code=[REDACTED]" in acc.getMessage() and "status" not in acc.getMessage()
    assert logsafe.redact('{"client_secret": "abc123def456"}') == '{"client_secret": "[REDACTED]"}'
    assert logsafe.redact("status_code=200") == "status_code=200"
