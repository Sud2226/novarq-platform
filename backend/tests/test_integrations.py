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
PROFILES = {
    "TOK-A": {"id": "APPSCOPED-A", "user_id": "17841499990000001", "username": "tmi_mumbai", "name": "TMI Mumbai",
              "account_type": "BUSINESS", "profile_picture_url": "https://cdn.example.com/a.jpg", "followers_count": 10, "media_count": 2},
    "TOK-B": {"id": "APPSCOPED-B", "user_id": "17841499990000002", "username": "tmi_india", "name": "TMI India",
              "account_type": "MEDIA_CREATOR", "followers_count": 20, "media_count": 5},
}


class MetaFake(FakeGraph):
    """Business Login + Graph fake with per-user tokens, a credential probe reply and the media/health endpoints."""

    def __init__(self, probe_reply=(400, {"error_type": "OAuthException", "code": 400,
                                          "error_message": "Matching code was not found or was already used"}),
                 next_user="A", insights_error=None, publish_limit_error=None, me_error=None, **kw):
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
        if path == "/oauth/access_token":
            if params.get("code") == "time-machine-credential-check":
                return httpx.Response(self.probe_reply[0], json=self.probe_reply[1])
            if params.get("client_secret") != self.expected_secret:
                return httpx.Response(400, json={"error_type": "OAuthException", "code": 400, "error_message": "Error validating client secret"})
            return httpx.Response(200, json={"data": [{"access_token": f"SHORT-{self.next_user}", "user_id": f"APPSCOPED-{self.next_user}",
                                                       "permissions": "instagram_business_basic,instagram_business_content_publish,instagram_business_manage_insights"}]})
        if path == "/access_token":
            return httpx.Response(200, json={"access_token": params["access_token"].replace("SHORT-", "TOK-"), "expires_in": 5183944})
        tok = params.get("access_token", "")
        if tok not in PROFILES:
            return httpx.Response(400, json={"error": {"message": "Error validating access token: session invalid", "type": "OAuthException", "code": 190}})
        if path.endswith("/me"):
            if self.me_error:
                return httpx.Response(400, json={"error": self.me_error})
            return httpx.Response(200, json=PROFILES[tok])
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
    r = client.put("/api/integrations/instagram/config", json={"app_id": "987654321012345", "app_secret": SECRET, **extra})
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
    assert [s["scope"] for s in cfg["scopes"]] == ["instagram_business_basic", "instagram_business_content_publish",
                                                   "instagram_business_manage_insights"]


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
    ({"app_id": "987654321012345", "app_secret": "short"}, "incomplete"),
    ({"api_version": "26"}, "v26.0"),
    ({"public_base_url": "http://srv2290730.hstgr.cloud"}, "https"),
    ({"public_base_url": "https://srv2290730.hstgr.cloud/somewhere"}, "domain"),
])
def test_config_validation_messages(client, body, needle):
    r = client.put("/api/integrations/instagram/config", json=body)
    assert r.status_code == 422 and needle in r.json()["detail"]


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
def test_validate_recognised_then_rejected(client, monkeypatch):
    save_db_creds(client)
    assert client.get("/api/integrations/instagram/status").json()["status"] == "credentials_saved"
    g = MetaFake()
    monkeypatch.setattr(ig, "http_client", g.client)
    res = client.post("/api/integrations/instagram/validate").json()
    assert res["result"]["status"] == "app_recognised"
    assert client.get("/api/integrations/instagram/status").json()["status"] == "awaiting_authorization"
    g.probe_reply = (400, {"error_type": "OAuthException", "code": 400, "error_message": "Invalid platform app"})
    res = client.post("/api/integrations/instagram/validate").json()
    assert res["result"]["status"] == "rejected"
    st = client.get("/api/integrations/instagram/status").json()
    assert st["status"] == "validation_failed" and "Invalid platform app" in st["detail"]
    # A new secret resets the old verdict
    client.put("/api/integrations/instagram/config", json={"app_secret": SECRET[::-1]})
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
    assert a["profile_picture_url"] == "https://cdn.example.com/a.jpg" and a["token_days_left"] >= 59
    assert {p["scope"]: p["status"] for p in a["permissions"]}["instagram_business_content_publish"] == "granted"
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
    client.put("/api/integrations/instagram/config", json={"app_id": "987654321012345", "app_secret": "f" * 32})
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
    assert perms["instagram_business_content_publish"] == "missing" and perms["instagram_business_basic"] == "verified"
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
    graph = [c[1] for c in g.calls if c[1].startswith("graph.instagram.com/v")]
    assert graph and all(p.startswith("graph.instagram.com/v25.0/") for p in graph)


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
    assert migrations.run(eng) == [1, 2]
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
