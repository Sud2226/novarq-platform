import os
import sys
import tempfile
from pathlib import Path

import pytest

_tmp = tempfile.mkdtemp(prefix="novarq-test-")
os.environ.setdefault("NOVARQ_DATABASE_URL", f"sqlite:///{_tmp}/test.db")
os.environ["NOVARQ_STORAGE_DIR"] = f"{_tmp}/storage"
os.environ["NOVARQ_RATE_LIMIT_PER_MINUTE"] = "100000"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402

SAMPLES = Path(__file__).resolve().parents[2] / "sample_data"


@pytest.fixture(scope="session", autouse=True)
def _schema():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


_n = [0]


def register(client, org="Acme Corp"):
    _n[0] += 1
    r = client.post("/api/auth/register", json={"organization_name": org, "full_name": "Owner", "email": f"owner{_n[0]}@example.com", "password": "Passw0rd!"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}, r.json()["user"]


@pytest.fixture
def owner(client):
    return register(client)


def upload(client, headers, path: Path, name: str | None = None, content: bytes | None = None):
    data = content if content is not None else path.read_bytes()
    r = client.post("/api/uploads", headers=headers, files={"file": (name or path.name, data)})
    assert r.status_code == 201, r.text
    return r.json()
