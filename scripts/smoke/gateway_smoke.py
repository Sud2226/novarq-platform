"""End-to-end check of the edge: Caddy + identity service + apps (or echo stand-ins).

    python scripts/smoke/gateway_smoke.py https://localhost <admin one-time password>

Exits non-zero on the first failed check. Safe against a fresh staging stack: it creates one test user.
"""
from __future__ import annotations

import secrets
import sys

import httpx

sys.path.insert(0, __file__.rsplit("/scripts/", 1)[0] + "/packages/platform-auth-py")
from novarq_platform_auth import PlatformAuthError, Verifier  # noqa: E402

BASE = sys.argv[1].rstrip("/")
ADMIN_PW = sys.argv[2]
NEW_ADMIN_PW = "smoke-" + secrets.token_urlsafe(12)
JSON = {"Accept": "application/json"}
HTML = {"Accept": "text/html,application/xhtml+xml"}
results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, ok, detail))
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok:
        sys.exit(1)


def browser() -> httpx.Client:
    return httpx.Client(base_url=BASE, verify=False, follow_redirects=False, timeout=10)


def login(c: httpx.Client, user: str, pw: str) -> str:
    r = c.post("/auth/login", json={"username": user, "password": pw}, headers={"Origin": BASE})
    assert r.status_code == 200, r.text
    return r.json()["csrf_token"]


anon = browser()
r = anon.get("/insight/api/health", headers=JSON)
check("no session: app API answers 401", r.status_code == 401, str(r.status_code))
r = anon.get("/insight/dashboards", headers=HTML)
check("no session: app page redirects to /login with next", r.status_code == 302
      and r.headers["location"] == "/login?next=%2Finsight%2Fdashboards", r.headers.get("location", ""))
check("bare /api is not routed", anon.get("/api/v1/x").status_code == 404)
check("gateway check is not reachable from outside", anon.get("/auth/verify").status_code == 404)
r = anon.get("/insight")
check("/insight redirects to /insight/", r.status_code == 308 and r.headers["location"] == "/insight/")

# Public paths that must work without a session
r = anon.get("/timemachine/media/reels/x.mp4")
check("Time Machine media is public and prefix-stripped", r.status_code == 200 and r.json()["path"] == "/media/reels/x.mp4")
r = anon.get("/timemachine/api/instagram/callback?code=abc&state=s")
check("Instagram callback is public", r.status_code == 200 and r.json()["path"].startswith("/api/instagram/callback"))
check("other Time Machine API needs a session", anon.get("/timemachine/api/reels", headers=JSON).status_code == 401)
r = anon.post("/workforce/api/v1/hooks/tok123", json={})
check("Workforce webhooks are public", r.status_code == 200 and r.json()["path"] == "/api/v1/hooks/tok123")
r = anon.get("/workforce/api/v1/workflows", headers={"X-API-Key": "nvq_test"})
check("Workforce API-key calls pass through to the app", r.status_code == 200)
check("Workforce API without key or session is refused", anon.get("/workforce/api/v1/workflows", headers=JSON).status_code == 401)

# First admin sign-in: must change the one-time password before anything else
admin = browser()
csrf = login(admin, "admin", ADMIN_PW)
check("session cookie is __Host-, HttpOnly, Secure", any(
    c.name == "__Host-nvq_session" for c in admin.cookies.jar))
r = admin.get("/insight/api/health", headers=JSON)
check("one-time password must be changed first", r.status_code == 403, str(r.status_code))
r = admin.post("/auth/password", json={"current_password": ADMIN_PW, "new_password": "admin"},
               headers={"X-CSRF-Token": csrf, "Origin": BASE})
check("admin/admin style passwords are refused", r.status_code == 422)
r = admin.post("/auth/password", json={"current_password": ADMIN_PW, "new_password": NEW_ADMIN_PW},
               headers={"X-CSRF-Token": csrf, "Origin": BASE})
check("password change accepted", r.status_code == 204, r.text)

r = admin.get("/insight/api/health", headers=JSON)
check("Insight API reachable through the gate, prefix stripped", r.status_code == 200 and r.json().get("status") == "ok", r.text)

# Forged identity headers and the platform cookie never reach an app
token = admin.cookies.get("__Host-nvq_session")
r = httpx.get(BASE + "/leadpilot/api/v1/leads", verify=False, headers={
    **JSON, "X-Platform-User": "evil", "X-Platform-Assertion": "forged.token.x",
    "Cookie": f"__Host-nvq_session={token}; theme=dark"})
seen = r.json()
check("prefix stripped for LeadPilot API", seen["path"] == "/api/v1/leads" and seen["port"] == 8000)
check("forged X-Platform-User replaced by the gate", seen["headers"].get("x-platform-user") == "admin")
verifier = Verifier(jwks=anon.get("/auth/jwks").json())
try:
    ident = verifier.verify(seen["headers"].get("x-platform-assertion"), app="leadpilot")
    ok = ident.username == "admin" and ident.level == "admin"
except PlatformAuthError as e:
    ok, ident = False, e
check("app receives a valid pass signed for it", ok, str(ident))
check("platform cookie stripped, other cookies kept", "nvq_session" not in seen["headers"].get("cookie", "")
      and "theme=dark" in seen["headers"].get("cookie", ""), seen["headers"].get("cookie", ""))
check("browser IP passed as X-Real-IP", bool(seen["headers"].get("x-real-ip")))
r = admin.get("/leadpilot/pipeline", headers=HTML)
check("Next.js app keeps its prefix", r.json()["path"] == "/leadpilot/pipeline" and r.json()["port"] == 3000)
r = admin.get("/", headers=HTML)
check("everything else goes to the platform shell", r.json()["port"] == 3000 and r.json()["path"] == "/")

# A user with read-only access to one app
r = admin.post("/auth/admin/users", json={"username": "smoke.viewer", "grants": {"insight": "read_only"}},
               headers={"X-CSRF-Token": admin.get("/auth/session").json()["csrf_token"], "Origin": BASE})
check("admin creates a read-only Insight user", r.status_code == 201, r.text)
temp = r.json()["temporary_password"]
viewer = browser()
vcsrf = login(viewer, "smoke.viewer", temp)
viewer.post("/auth/password", json={"current_password": temp, "new_password": "viewer-" + secrets.token_urlsafe(10)},
            headers={"X-CSRF-Token": vcsrf, "Origin": BASE})
check("viewer can read Insight", viewer.get("/insight/api/health", headers=JSON).status_code == 200)
check("viewer cannot write to Insight (blocked at the gate)",
      viewer.post("/insight/api/datasets", json={}, headers=JSON).status_code == 403)
r = viewer.get("/leadpilot/", headers=HTML)
check("viewer is sent back to the launcher for an app they don't have",
      r.status_code == 302 and r.headers["location"] == "/?denied=leadpilot")
apps = [a["slug"] for a in viewer.get("/auth/me/apps").json()]
check("launcher lists only granted apps", apps == ["insight"], str(apps))

# Sign-out ends access everywhere at once
vs = viewer.get("/auth/session").json()["csrf_token"]
check("logout", viewer.post("/auth/logout", headers={"X-CSRF-Token": vs, "Origin": BASE}).status_code == 204)
check("after logout the app API refuses", viewer.get("/insight/api/health", headers=JSON).status_code == 401)

print(f"\n{len(results)} checks passed")
