from tests.conftest import register, add_user, SAMPLES


def test_register_login_me(client):
    h, data = register(client, email="founder@acme-test.com")
    assert data["organisation"]["plan"] == "starter"
    r = client.post("/api/v1/auth/login", json={"email": "founder@acme-test.com", "password": "Passw0rd!"})
    assert r.status_code == 200
    me = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer " + r.json()["access_token"]}).json()
    assert me["user"]["role"] == "org_admin" and "workflows.write" in me["permissions"]
    assert client.post("/api/v1/auth/login", json={"email": "founder@acme-test.com", "password": "wrong-pass1"}).status_code == 401
    assert len(client.get("/api/v1/departments", headers=h).json()) == 6


def test_weak_password_and_duplicate_email(client):
    r = client.post("/api/v1/auth/register", json={"org_name": "X Co", "full_name": "A B", "email": "weak@x.com",
                                                   "password": "short"})
    assert r.status_code == 422
    register(client, email="dup@x.com")
    r = client.post("/api/v1/auth/register", json={"org_name": "Y Co", "full_name": "A B", "email": "dup@x.com",
                                                   "password": "Passw0rd!"})
    assert r.status_code == 409


def test_logout_revokes_token(client):
    h, _ = register(client)
    assert client.post("/api/v1/auth/logout", headers=h).status_code == 200
    assert client.get("/api/v1/auth/me", headers=h).status_code == 401


def test_unauthenticated_rejected(client):
    assert client.get("/api/v1/employees").status_code == 401


def test_tenant_isolation(client):
    a, _ = register(client, "OrgA")
    b, _ = register(client, "OrgB")
    emp = client.post("/api/v1/employees", headers=a, json={"name": "Invoice Bot A"}).json()
    wf = client.post("/api/v1/workflows", headers=a, json={"name": "WF A"}).json()
    with open(SAMPLES / "invoice_kaveri_KPS-2026-1187.pdf", "rb") as f:
        doc = client.post("/api/v1/documents", headers=a, files={"file": ("inv.pdf", f, "application/pdf")}).json()
    for path in (f"/api/v1/employees/{emp['id']}", f"/api/v1/workflows/{wf['id']}", f"/api/v1/documents/{doc['id']}",
                 f"/api/v1/documents/{doc['id']}/file", f"/api/v1/documents/{doc['id']}/pages/1"):
        assert client.get(path, headers=b).status_code == 404, path
    assert client.patch(f"/api/v1/employees/{emp['id']}", headers=b, json={"name": "hijack"}).status_code == 404
    assert client.post(f"/api/v1/workflows/{wf['id']}/run", headers=b, json={}).status_code == 404
    assert client.get("/api/v1/employees", headers=b).json() == []
    assert client.get("/api/v1/documents", headers=b).json() == []
    assert client.get("/api/v1/dashboard/summary", headers=b).json()["documents_processed"] == 0
    # cross-org reference in a payload is rejected too
    b_emp = client.post("/api/v1/employees", headers=b, json={"name": "B bot"}).json()
    assert client.post("/api/v1/workflows", headers=a, json={"name": "xx", "digital_employee_id": b_emp["id"]}).status_code == 404


def test_rbac(client):
    admin, _ = register(client)
    viewer, _ = add_user(client, admin, "viewer")
    approver, _ = add_user(client, admin, "approver")
    assert client.get("/api/v1/employees", headers=viewer).status_code == 200
    assert client.post("/api/v1/employees", headers=viewer, json={"name": "nope"}).status_code == 403
    assert client.post("/api/v1/workflows", headers=approver, json={"name": "nope"}).status_code == 403
    assert client.get("/api/v1/audit-logs", headers=viewer).status_code == 403
    auditor, _ = add_user(client, admin, "auditor")
    assert client.get("/api/v1/audit-logs", headers=auditor).status_code == 200


def test_api_key_scopes(client):
    h, _ = register(client)
    wf = client.post("/api/v1/workflows", headers=h, json={"name": "API WF"}).json()
    k = client.post("/api/v1/api-keys", headers=h, json={"name": "erp", "scopes": ["workflows.read"]}).json()
    kh = {"X-API-Key": k["key"]}
    assert client.get("/api/v1/workflows", headers=kh).status_code == 200
    assert client.post(f"/api/v1/workflows/{wf['id']}/run", headers=kh, json={}).status_code == 403
    client.delete(f"/api/v1/api-keys/{k['id']}", headers=h)
    assert client.get("/api/v1/workflows", headers=kh).status_code == 401
