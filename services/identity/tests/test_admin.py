import pytest
from conftest import PG, PASSWORD, login, make_user, verify
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import engine
from app.main import app


@pytest.fixture
def root(client):
    make_user("root", role="super_admin")
    return client, login(client, "root")


def test_admin_screens_need_an_admin(client):
    make_user("asha", grants={"insight": "admin"})
    login(client, "asha")
    for path in ("/auth/admin/users", "/auth/admin/apps", "/auth/admin/audit", "/auth/admin/health"):
        assert client.get(path).status_code == 403, path


def test_create_user_with_grants_and_a_one_time_password(root):
    client, csrf = root
    r = client.post("/auth/admin/users", headers={"X-CSRF-Token": csrf}, json={
        "username": "user.a", "full_name": "User A", "email": "a@example.com", "platform_role": "standard",
        "grants": {"leadpilot": "admin", "insight": "read_only", "workforce": "admin"},
    })
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["must_change_password"] is True
    assert body["grants"] == {"leadpilot": "admin", "insight": "read_only", "workforce": "admin"}
    user = TestClient(app)
    login(user, "user.a", body["temporary_password"])
    assert verify(user, "/leadpilot/api/x").status_code == 403  # must change password first


def test_bad_input_is_rejected(root):
    client, csrf = root
    h = {"X-CSRF-Token": csrf}
    assert client.post("/auth/admin/users", headers=h, json={"username": "Bad Name!"}).status_code == 422
    assert client.post("/auth/admin/users", headers=h, json={"username": "ok", "grants": {"insight": "owner"}}).status_code == 422
    assert client.post("/auth/admin/users", headers=h, json={"username": "ok", "grants": {"nope": "admin"}}).status_code == 422
    assert client.post("/auth/admin/users", headers=h, json={"username": "ok", "platform_role": "god"}).status_code == 422
    assert client.post("/auth/admin/users", headers=h, json={"username": "root"}).status_code == 409


def test_platform_admin_cannot_touch_super_admins(client):
    root = make_user("root", role="super_admin")
    make_user("padmin", role="platform_admin")
    csrf = login(client, "padmin")
    h = {"X-CSRF-Token": csrf}
    assert client.post("/auth/admin/users", headers=h, json={"username": "x2", "platform_role": "super_admin"}).status_code == 403
    assert client.patch(f"/auth/admin/users/{root.id}", headers=h, json={"status": "disabled"}).status_code == 403
    assert client.post(f"/auth/admin/users/{root.id}/reset-password", headers=h).status_code == 403
    assert client.post("/auth/admin/users", headers=h, json={"username": "x3", "platform_role": "manager"}).status_code == 201


def test_last_super_admin_cannot_be_demoted_or_disabled(root):
    client, csrf = root
    other = make_user("root2", role="super_admin")
    h = {"X-CSRF-Token": csrf}
    assert client.patch(f"/auth/admin/users/{other.id}", headers=h, json={"platform_role": "manager"}).status_code == 200
    me = client.get("/auth/session").json()["user"]["id"]
    assert client.patch(f"/auth/admin/users/{me}", headers=h, json={"platform_role": "manager"}).status_code == 409


def test_admin_writes_need_csrf(root):
    client, _ = root
    assert client.post("/auth/admin/users", json={"username": "nocsrf"}).status_code == 403


def test_reset_password_signs_the_user_out(root):
    client, csrf = root
    asha = make_user("asha", grants={"insight": "standard"})
    user = TestClient(app)
    login(user, "asha")
    r = client.post(f"/auth/admin/users/{asha.id}/reset-password", headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200 and len(r.json()["temporary_password"]) >= 20
    assert user.get("/auth/session").status_code == 401
    assert user.post("/auth/login", json={"username": "asha", "password": PASSWORD}).status_code == 401


def test_audit_log_records_admin_actions(root):
    client, csrf = root
    client.post("/auth/admin/users", headers={"X-CSRF-Token": csrf}, json={"username": "audited", "grants": {"insight": "standard"}})
    actions = [e["action"] for e in client.get("/auth/admin/audit").json()]
    assert actions[:2] == ["user.create", "login.success"]
    assert "temporary_password" not in str(client.get("/auth/admin/audit").json())


@pytest.mark.skipif(not PG, reason="the append-only trigger is Postgres-only")
def test_audit_log_is_append_only_in_postgres(root):
    with pytest.raises(Exception, match="append-only"):
        with engine().begin() as c:
            c.execute(text("UPDATE audit_logs SET action = 'x'"))
    with pytest.raises(Exception, match="append-only"):
        with engine().begin() as c:
            c.execute(text("DELETE FROM audit_logs"))


def test_app_registry_edits_and_hidden_apps(root):
    client, csrf = root
    h = {"X-CSRF-Token": csrf}
    assert client.patch("/auth/admin/apps/dataforge", headers=h, json={"visible": False, "name": "DataForge"}).status_code == 200
    assert client.patch("/auth/admin/apps/dataforge", headers=h, json={"status": "on fire"}).status_code == 422
    assert "dataforge" not in {a["slug"] for a in client.get("/auth/me/apps").json()}
    apps = {a["slug"]: a for a in client.get("/auth/admin/apps").json()}
    assert apps["dataforge"]["name"] == "DataForge" and apps["dataforge"]["visible"] is False


def test_health_marks_unreachable_apps_offline(root):
    client, csrf = root
    client.patch("/auth/admin/apps/insight", headers={"X-CSRF-Token": csrf}, json={"maintenance": True})
    for slug in ("leadpilot", "dataforge", "workforce", "timemachine"):
        client.patch(f"/auth/admin/apps/{slug}", headers={"X-CSRF-Token": csrf}, json={"health_url": "http://127.0.0.1:9/api/health"})
    badges = {a["slug"]: a["badge"] for a in client.get("/auth/admin/health").json()["apps"]}
    assert badges["insight"] == "maintenance"
    assert badges["leadpilot"] == badges["dataforge"] == badges["workforce"] == badges["timemachine"] == "offline"


def test_favorites_and_notifications(root):
    client, csrf = root
    h = {"X-CSRF-Token": csrf}
    assert client.put("/auth/me/favorites/insight", headers=h).status_code == 204
    assert client.put("/auth/me/favorites/insight", headers=h).status_code == 204  # idempotent
    assert {a["slug"]: a["favorite"] for a in client.get("/auth/me/apps").json()}["insight"] is True
    client.post("/auth/admin/notifications", headers=h, json={"title": "Maintenance tonight", "body": "From 11 pm"})
    notes = client.get("/auth/me/notifications").json()
    assert notes[0]["title"] == "Maintenance tonight"


def test_hidden_apps_are_left_out_of_the_session_switcher(root):
    client, csrf = root
    client.patch("/auth/admin/apps/dataforge", headers={"X-CSRF-Token": csrf}, json={"visible": False})
    apps = [a["app"] for a in client.get("/auth/session").json()["access"]]
    assert "dataforge" not in apps and "insight" in apps


def test_timestamps_carry_their_utc_offset(root):
    client, _ = root
    users = client.get("/auth/admin/users").json()
    assert all(u["created_at"].endswith("+00:00") for u in users)
    assert client.get("/auth/admin/audit").json()[0]["at"].endswith("+00:00")
