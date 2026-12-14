from .conftest import add_member, register


def test_register_login_me(client):
    api = register(client, "Asha", "Asha Studio")
    r = client.post("/api/v1/auth/login", json={"email": api.email, "password": "password123"})
    assert r.status_code == 200
    me = api.get("/auth/me").json()
    assert me["workspaces"][0]["role"] == "owner"
    assert me["workspaces"][0]["name"] == "Asha Studio"


def test_bad_password_and_duplicate_email(client):
    api = register(client)
    assert client.post("/api/v1/auth/login", json={"email": api.email, "password": "nope-nope"}).status_code == 401
    assert client.post("/api/v1/auth/register", json={"full_name": "X", "email": api.email, "password": "password123"}).status_code == 409


def test_refresh_rotation_and_reuse_detection(client):
    api = register(client)
    r1 = client.post("/api/v1/auth/refresh", json={"refresh_token": api.refresh})
    assert r1.status_code == 200
    new_rt = r1.json()["refresh_token"]
    # reusing the old token revokes the whole family, including the new one
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": api.refresh}).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": new_rt}).status_code == 401


def test_logout_revokes(client):
    api = register(client)
    assert client.post("/api/v1/auth/logout", json={"refresh_token": api.refresh}).status_code == 204
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": api.refresh}).status_code == 401


def test_password_reset(client):
    api = register(client)
    r = client.post("/api/v1/auth/password-reset/request", json={"email": api.email})
    tok = r.json()["dev_reset_token"]
    assert client.post("/api/v1/auth/password-reset/confirm", json={"token": tok, "new_password": "brandnew123"}).status_code == 204
    assert client.post("/api/v1/auth/login", json={"email": api.email, "password": "brandnew123"}).status_code == 200
    assert client.post("/api/v1/auth/password-reset/confirm", json={"token": tok, "new_password": "again12345"}).status_code == 400


def test_unauthenticated_rejected(client):
    assert client.get("/api/v1/leads").status_code == 401
    assert client.get("/api/v1/leads", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_invite_and_roles(client, owner):
    rep = add_member(client, owner, "rep")
    members = owner.get(f"/workspaces/{owner.ws}/members").json()
    assert {m["role"] for m in members} == {"owner", "rep"}
    # reps cannot invite or change roles
    assert rep.post(f"/workspaces/{owner.ws}/members", {"email": "x@example.com", "role": "rep"}).status_code == 403
    rep_member = next(m for m in members if m["role"] == "rep")
    assert rep.patch(f"/workspaces/{owner.ws}/members/{rep_member['id']}", {"role": "manager"}).status_code == 403
    # owner promotes
    assert owner.patch(f"/workspaces/{owner.ws}/members/{rep_member['id']}", {"role": "manager"}).json()["role"] == "manager"
    # cannot remove the last owner
    own = next(m for m in members if m["role"] == "owner")
    assert owner.patch(f"/workspaces/{owner.ws}/members/{own['id']}", {"role": "admin"}).status_code == 400


def test_admin_cannot_grant_owner(client, owner):
    admin = add_member(client, owner, "admin")
    rep = add_member(client, owner, "rep")
    rep_m = next(m for m in owner.get(f"/workspaces/{owner.ws}/members").json() if m["user_id"] == rep.user_id)
    assert admin.patch(f"/workspaces/{owner.ws}/members/{rep_m['id']}", {"role": "owner"}).status_code == 403
    assert admin.patch(f"/workspaces/{owner.ws}/members/{rep_m['id']}", {"role": "manager"}).status_code == 200


def test_multiple_workspaces(client, owner):
    r = owner.post("/workspaces", {"name": "Second"})
    assert r.status_code == 201
    ws2 = r.json()["id"]
    owner.post("/leads", {"title": "only in ws2"}, ws=ws2)
    assert owner.get("/leads", ws=ws2).json()["total"] == 1
    assert owner.get("/leads").json()["total"] == 0
