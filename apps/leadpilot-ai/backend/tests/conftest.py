import os
import subprocess
import sys
import uuid

import pytest

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://leadpilot:leadpilot@localhost:5432/leadpilot_test")
os.environ["AI_PROVIDER"] = "mock"
os.environ["LOGIN_RATE_LIMIT_PER_MINUTE"] = "1000"
os.environ["REDIS_URL"] = "redis://localhost:1/0"  # force the in-memory limiter

from sqlalchemy import create_engine, text  # noqa: E402

HERE = os.path.dirname(os.path.dirname(__file__))


@pytest.fixture(scope="session", autouse=True)
def _schema():
    eng = create_engine(os.environ["DATABASE_URL"])
    with eng.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    eng.dispose()
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=HERE, check=True, env=os.environ.copy())
    yield


@pytest.fixture(scope="session")
def client(_schema):
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c


class Api:
    def __init__(self, client, token, workspace_id):
        self.c, self.token, self.ws = client, token, workspace_id

    def h(self, ws=None):
        return {"Authorization": f"Bearer {self.token}", "X-Workspace-Id": str(ws or self.ws)}

    def get(self, path, ws=None, **kw):
        return self.c.get("/api/v1" + path, headers=self.h(ws), **kw)

    def post(self, path, json=None, ws=None, **kw):
        return self.c.post("/api/v1" + path, json=json, headers=self.h(ws), **kw)

    def patch(self, path, json=None, ws=None):
        return self.c.patch("/api/v1" + path, json=json, headers=self.h(ws))

    def delete(self, path, ws=None):
        return self.c.delete("/api/v1" + path, headers=self.h(ws))


def register(client, name="Test User", workspace="Acme", invite_token=None, email=None):
    email = email or f"{uuid.uuid4().hex[:10]}@example.com"
    body = {"full_name": name, "email": email, "password": "password123", "workspace_name": workspace}
    if invite_token:
        body["invite_token"] = invite_token
    r = client.post("/api/v1/auth/register", json=body)
    assert r.status_code == 201, r.text
    tok = r.json()
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok['access_token']}"}).json()
    ws = me["workspaces"][0]["id"] if me["workspaces"] else None
    api = Api(client, tok["access_token"], ws)
    api.email, api.refresh, api.user_id = email, tok["refresh_token"], me["user"]["id"]
    return api


@pytest.fixture
def owner(client):
    return register(client, "Olivia Owner", "Tenant A")


@pytest.fixture
def other_tenant(client):
    return register(client, "Bob Other", "Tenant B")


def add_member(client, owner: Api, role: str) -> Api:
    email = f"{role}-{uuid.uuid4().hex[:8]}@example.com"
    r = owner.post(f"/workspaces/{owner.ws}/members", {"email": email, "role": role})
    assert r.status_code == 201, r.text
    m = register(client, f"{role.title()} Person", invite_token=r.json()["invite_token"], email=email)
    assert m.ws == owner.ws
    return m
