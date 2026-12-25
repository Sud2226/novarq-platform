import pytest
from conftest import login, make_user, verify

from novarq_platform_auth import PlatformAuthError, Verifier


def _verifier(client) -> Verifier:
    return Verifier(jwks=client.get("/auth/jwks").json())


def test_no_session_api_gets_401_and_page_gets_login_redirect(client):
    assert verify(client, "/insight/api/datasets").status_code == 401
    r = verify(client, "/insight/dashboards/7?tab=2", accept="text/html,application/xhtml+xml")
    assert r.status_code == 302
    assert r.headers["location"] == "/login?next=%2Finsight%2Fdashboards%2F7%3Ftab%3D2"


def test_granted_user_gets_a_pass_only_that_app_accepts(client):
    make_user("asha", grants={"insight": "read_only"})
    login(client, "asha")
    r = verify(client, "/insight/api/datasets")
    assert r.status_code == 200
    assert r.headers["x-platform-user"] == "asha" and r.headers["x-platform-app-role"] == "read_only"
    v = _verifier(client)
    ident = v.verify(r.headers["x-platform-assertion"], app="insight")
    assert ident.username == "asha" and ident.level == "read_only" and not ident.at_least("standard")
    with pytest.raises(PlatformAuthError):
        v.verify(r.headers["x-platform-assertion"], app="leadpilot")


def test_forged_and_tampered_passes_are_rejected(client):
    make_user("asha", grants={"insight": "standard"})
    login(client, "asha")
    token = verify(client, "/insight/api/x").headers["x-platform-assertion"]
    v = _verifier(client)
    head, body, sig = token.split(".")
    with pytest.raises(PlatformAuthError):
        v.verify(f"{head}.{body}.{sig[:-4]}AAAA", app="insight")
    with pytest.raises(PlatformAuthError):
        v.verify(None, app="insight")
    import jwt
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    other_key = jwt.encode({"aud": "novarq:insight", "iss": "novarq-platform", "sub": "x", "role": "admin",
                            "iat": 1, "exp": 4102444800}, Ed25519PrivateKey.generate(), algorithm="EdDSA",
                           headers={"kid": jwt.get_unverified_header(token)["kid"]})
    with pytest.raises(PlatformAuthError):
        v.verify(other_key, app="insight")


def test_read_only_access_blocks_writes_at_the_gateway(client):
    make_user("asha", grants={"timemachine": "read_only"})
    login(client, "asha")
    assert verify(client, "/timemachine/api/reels").status_code == 200
    assert verify(client, "/timemachine/api/reels", method="POST").status_code == 403
    assert verify(client, "/timemachine/api/reels/1", method="DELETE").status_code == 403


def test_apps_with_their_own_viewer_role_get_read_only_writes_and_decide_themselves(client):
    make_user("asha", grants={"insight": "read_only"})
    login(client, "asha")
    r = verify(client, "/insight/api/auth/platform", method="POST")
    assert r.status_code == 200 and r.headers["x-platform-app-role"] == "read_only"


def test_no_grant_means_403_for_api_and_a_redirect_for_pages(client):
    make_user("asha", grants={"insight": "standard"})
    login(client, "asha")
    assert verify(client, "/dataforge/api/datasets").status_code == 403
    r = verify(client, "/dataforge/", accept="text/html")
    assert r.status_code == 302 and r.headers["location"] == "/?denied=dataforge"


def test_prefix_match_is_exact(client):
    make_user("asha", grants={"insight": "standard"})
    login(client, "asha")
    assert verify(client, "/insightful/api/x").status_code == 403
    assert verify(client, "/insight").status_code == 200


def test_super_admin_is_admin_everywhere(client):
    make_user("root", role="super_admin")
    login(client, "root")
    for app in ("leadpilot", "insight", "dataforge", "workforce", "timemachine"):
        r = verify(client, f"/{app}/api/x", method="DELETE")
        assert r.status_code == 200 and r.headers["x-platform-app-role"] == "admin"


def test_revoking_access_or_disabling_takes_effect_immediately(client):
    make_user("root", role="super_admin")
    asha = make_user("asha", grants={"insight": "standard", "leadpilot": "manager"})
    from fastapi.testclient import TestClient
    from app.main import app

    admin = TestClient(app)
    csrf = login(admin, "root")
    login(client, "asha")
    assert verify(client, "/insight/api/x").status_code == 200  # now cached
    r = admin.put(f"/auth/admin/users/{asha.id}/grants", json={"grants": {"insight": None}}, headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200 and r.json()["grants"] == {"leadpilot": "manager"}
    assert verify(client, "/insight/api/x").status_code == 403
    assert verify(client, "/leadpilot/api/x").status_code == 200
    admin.patch(f"/auth/admin/users/{asha.id}", json={"status": "disabled"}, headers={"X-CSRF-Token": csrf})
    assert verify(client, "/leadpilot/api/x").status_code == 401


def test_maintenance_blocks_everyone_but_app_admins(client):
    make_user("root", role="super_admin")
    make_user("asha", grants={"workforce": "standard"})
    make_user("wadmin", grants={"workforce": "admin"})
    from fastapi.testclient import TestClient
    from app.main import app

    admin = TestClient(app)
    csrf = login(admin, "root")
    admin.patch("/auth/admin/apps/workforce", json={"maintenance": True, "maintenance_message": "Back at 6 pm"},
                headers={"X-CSRF-Token": csrf})
    login(client, "asha")
    r = verify(client, "/workforce/api/v1/workflows")
    assert r.status_code == 503 and r.json()["detail"] == "Back at 6 pm"
    other = TestClient(app)
    login(other, "wadmin")
    assert verify(other, "/workforce/api/v1/workflows").status_code == 200


def test_page_loads_record_last_access_for_the_launcher(client):
    make_user("asha", grants={"insight": "standard", "leadpilot": "standard"})
    login(client, "asha")
    verify(client, "/insight/", accept="text/html")
    verify(client, "/leadpilot/api/v1/leads")  # API calls don't count as opening the app
    apps = {a["slug"]: a for a in client.get("/auth/me/apps").json()}
    assert set(apps) == {"insight", "leadpilot"}
    assert apps["insight"]["last_accessed_at"] and apps["insight"]["open_count"] == 1
    assert apps["leadpilot"]["last_accessed_at"] is None


def test_jwks_publishes_only_public_ed25519_keys(client):
    keys = client.get("/auth/jwks").json()["keys"]
    assert len(keys) == 1 and keys[0]["kty"] == "OKP" and keys[0]["crv"] == "Ed25519" and "d" not in keys[0]



def test_agent_lab_needs_its_own_grant(client):
    make_user("ravi", grants={"timemachine": "admin"})
    login(client, "ravi")
    assert verify(client, "/agents/outreach/_stcore/health").status_code == 403
    r = verify(client, "/agents/", accept="text/html")
    assert r.status_code == 302 and r.headers["location"] == "/?denied=agents"
    client.post("/auth/logout")
    make_user("meera", grants={"agents": "admin"})
    login(client, "meera")
    for uri in ("/agents/", "/agents/outreach/_stcore/health", "/agents/adk/list-apps", "/agents/voice/"):
        assert verify(client, uri).status_code == 200, uri
    ident = _verifier(client).verify(verify(client, "/agents/adk/list-apps").headers["x-platform-assertion"], app="agents")
    assert ident.username == "meera"
