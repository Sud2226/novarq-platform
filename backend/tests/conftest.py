import os
import tempfile
from pathlib import Path

os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL",
                                            "postgresql+psycopg://novarq:novarq@localhost:5432/novarq_test")
os.environ["EXECUTION_INLINE"] = "true"
os.environ["STORAGE_BACKEND"] = "local"
os.environ["STORAGE_PATH"] = tempfile.mkdtemp(prefix="novarq-test-")
os.environ["RATE_LIMIT_PER_MINUTE"] = "0"
os.environ["LLM_PROVIDER"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.db import Base, engine, SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed_reference  # noqa: E402

SAMPLES = Path(__file__).resolve().parents[2] / "samples"


@pytest.fixture(scope="session", autouse=True)
def schema():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    db = SessionLocal()
    seed_reference(db)
    db.close()
    yield


@pytest.fixture
def client():
    return TestClient(app)


_n = [0]


def register(client, org="Acme", email=None):
    _n[0] += 1
    email = email or f"user{_n[0]}_{os.getpid()}@example.com"
    r = client.post("/api/v1/auth/register", json={"org_name": f"{org} {_n[0]}", "org_type": "small",
                                                   "industry": "Manufacturing", "full_name": "Test Admin",
                                                   "email": email, "password": "Passw0rd!"})
    assert r.status_code == 201, r.text
    tok = r.json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}, r.json()


@pytest.fixture
def admin(client):
    h, _ = register(client)
    return h


def add_user(client, h, role, dept_name=None):
    depts = {d["name"]: d["id"] for d in client.get("/api/v1/departments", headers=h).json()}
    _n[0] += 1
    email = f"{role}{_n[0]}_{os.getpid()}@example.com"
    r = client.post("/api/v1/users", headers=h, json={"email": email, "full_name": f"{role} user", "role": role,
                                                      "department_id": depts.get(dept_name), "password": "Passw0rd!"})
    assert r.status_code == 201, r.text
    tok = client.post("/api/v1/auth/login", json={"email": email, "password": "Passw0rd!"}).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}, r.json()


def import_eml(client, h, name):
    with open(SAMPLES / name, "rb") as f:
        r = client.post("/api/v1/emails/import", headers=h, files={"file": (name, f, "message/rfc822")})
    assert r.status_code == 201, r.text
    return r.json()
