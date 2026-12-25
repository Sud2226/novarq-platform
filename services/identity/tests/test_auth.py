from conftest import PASSWORD, login, make_user, verify

from app.bootstrap import main as bootstrap
from app.db import new_session
from app.models import AuditLog, User
from sqlalchemy import select


def test_login_sets_a_hardened_cookie_and_returns_the_session(client):
    make_user("asha", grants={"insight": "read_only"})
    r = client.post("/auth/login", json={"username": "Asha", "password": PASSWORD})
    assert r.status_code == 200
    cookie = r.headers["set-cookie"]
    assert "nvq_session=" in cookie and "HttpOnly" in cookie and "SameSite=lax" in cookie and "Path=/" in cookie
    body = r.json()
    assert body["user"]["username"] == "asha"
    assert body["access"] == [{"app": "insight", "name": "NOVARQ Insight", "level": "read_only"}]
    assert client.get("/auth/session").json()["csrf_token"] == body["csrf_token"]


def test_wrong_password_and_unknown_user_get_the_same_answer(client):
    make_user("asha")
    a = client.post("/auth/login", json={"username": "asha", "password": "nope-nope-nope"})
    b = client.post("/auth/login", json={"username": "nobody", "password": "nope-nope-nope"})
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json() == {"detail": "Wrong username or password"}
    db = new_session()
    assert [r.action for r in db.scalars(select(AuditLog))] == ["login.failure", "login.failure"]
    db.close()


def test_repeated_failures_lock_the_account(client):
    make_user("asha")
    for _ in range(8):
        client.post("/auth/login", json={"username": "asha", "password": "wrong-password-x"},
                    headers={"X-Real-IP": "10.0.0.1"})
    r = client.post("/auth/login", json={"username": "asha", "password": PASSWORD}, headers={"X-Real-IP": "10.0.0.2"})
    assert r.status_code == 429 and "Try again" in r.json()["detail"]


def test_login_attempts_are_rate_limited_per_ip(client):
    make_user("asha")
    codes = [client.post("/auth/login", json={"username": "x", "password": "y"}).status_code for _ in range(11)]
    assert codes[:10] == [401] * 10 and codes[10] == 429


def test_cross_site_login_post_is_refused(client):
    make_user("asha")
    r = client.post("/auth/login", json={"username": "asha", "password": PASSWORD}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403


def test_disabled_user_cannot_sign_in(client):
    make_user("asha", status="disabled")
    assert client.post("/auth/login", json={"username": "asha", "password": PASSWORD}).status_code == 401


def test_logout_needs_csrf_and_ends_the_session_everywhere(client):
    make_user("asha", grants={"insight": "standard"})
    csrf = login(client, "asha")
    assert verify(client, "/insight/api/datasets").status_code == 200
    assert client.post("/auth/logout").status_code == 403  # no CSRF token
    assert client.post("/auth/logout", headers={"X-CSRF-Token": csrf}).status_code == 204
    assert client.get("/auth/session").status_code == 401
    assert verify(client, "/insight/api/datasets").status_code == 401


def test_password_change_enforces_policy_and_ends_other_sessions(client):
    from fastapi.testclient import TestClient
    from app.main import app

    make_user("asha", must_change=True, grants={"insight": "standard"})
    other = TestClient(app)
    login(other, "asha")
    csrf = login(client, "asha")
    for weak in ("admin", "short", "asha", "aaaaaaaaaaaaaaaa"):
        r = client.post("/auth/password", json={"current_password": PASSWORD, "new_password": weak},
                        headers={"X-CSRF-Token": csrf})
        assert r.status_code == 422, weak
    r = client.post("/auth/password", json={"current_password": PASSWORD, "new_password": "a much better passphrase"},
                    headers={"X-CSRF-Token": csrf})
    assert r.status_code == 204
    assert client.get("/auth/session").json()["must_change_password"] is False
    assert other.get("/auth/session").status_code == 401  # the other browser was signed out


def test_bootstrap_creates_admin_with_one_time_password(client, capsys):
    assert bootstrap([]) == 0
    out = capsys.readouterr().out
    password = out.split("One-time password: ")[1].split()[0]
    assert len(password) >= 20
    db = new_session()
    admin = db.scalar(select(User).where(User.username == "admin"))
    assert admin.platform_role == "super_admin" and admin.must_change_password
    db.close()

    csrf = login(client, "admin", password)
    # Until the password is changed, the admin can't open any app or admin screen.
    assert verify(client, "/insight/", accept="text/html").headers["location"].startswith("/account/password")
    assert client.get("/auth/admin/users").status_code == 403
    assert client.post("/auth/password", json={"current_password": password, "new_password": "admin"},
                       headers={"X-CSRF-Token": csrf}).status_code == 422
    assert bootstrap([]) == 0 and "nothing to create" in capsys.readouterr().out


def test_bootstrap_reset_admin_issues_new_password_and_signs_out(client, capsys):
    bootstrap([])
    first = capsys.readouterr().out.split("One-time password: ")[1].split()[0]
    login(client, "admin", first)
    assert bootstrap(["--reset-admin"]) == 0
    second = capsys.readouterr().out.split("One-time password: ")[1].split()[0]
    assert second != first
    assert client.get("/auth/session").status_code == 401
    login(client, "admin", second)


def test_bootstrap_visible_limits_the_launcher_to_deployed_apps(client, capsys):
    assert bootstrap(["--visible", "timemachine"]) == 0
    from app.db import new_session as ns
    from app.models import Application
    db = ns()
    vis = {a.slug: a.visible for a in db.scalars(select(Application))}
    db.close()
    assert vis == {"leadpilot": False, "insight": False, "dataforge": False, "workforce": False, "timemachine": True, "agents": False}


def test_several_public_addresses_are_accepted_as_origins(client, monkeypatch):
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "public_base_url", "https://novarq-ai.tech, https://srv2290730.hstgr.cloud")
    make_user("asha")
    for origin, code in (("https://srv2290730.hstgr.cloud", 200), ("https://novarq-ai.tech", 200), ("https://evil.example", 403)):
        r = client.post("/auth/login", json={"username": "asha", "password": PASSWORD}, headers={"Origin": origin})
        assert r.status_code == code, origin


def test_bootstrap_show_and_hide_change_one_app_at_a_time(client, capsys):
    from app import bootstrap, registry
    from app.db import new_session

    assert bootstrap.main(["--visible", "timemachine"]) == 0
    assert bootstrap.main(["--show", "insight"]) == 0
    db = new_session()
    try:
        shown = {a["slug"] for a in registry.all_apps(db) if a["visible"]}
    finally:
        db.close()
    assert shown == {"timemachine", "insight"}
    assert bootstrap.main(["--hide", "timemachine"]) == 0
    assert bootstrap.main(["--show", "nosuchapp"]) == 2
    assert "Launcher shows: insight." in capsys.readouterr().out
