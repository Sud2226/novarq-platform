"""Runs against SQLite by default, or Postgres when TEST_DATABASE_URL is set (CI does both)."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

HERE = Path(__file__).resolve().parents[1]
_tmp = Path(tempfile.mkdtemp(prefix="identity-test-"))
_key = _tmp / "signing.pem"
_key.write_bytes(Ed25519PrivateKey.generate().private_bytes(
    serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))

os.environ.update({
    "DATABASE_URL": os.environ.get("TEST_DATABASE_URL", f"sqlite:///{_tmp / 'test.db'}"),
    "ENVIRONMENT": "test",
    "PUBLIC_BASE_URL": "http://testserver",
    "COOKIE_SECURE": "false",
    "SIGNING_KEY_FILE": str(_key),
    "SESSION_CACHE_SECONDS": "30",
})
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "packages" / "platform-auth-py"))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app import registry, sessions  # noqa: E402
from app.db import Base, engine, new_session  # noqa: E402
from app.main import app  # noqa: E402
from app.models import AppGrant, User  # noqa: E402
from app.ratelimit import login_limiter  # noqa: E402
from app.security import hash_password  # noqa: E402

PG = engine().dialect.name == "postgresql"
PASSWORD = "correct horse battery staple"


@pytest.fixture(scope="session", autouse=True)
def schema():
    if PG:
        with engine().begin() as c:
            c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=HERE, check=True,
                       env=os.environ.copy())
    else:
        Base.metadata.create_all(engine())
    yield


@pytest.fixture(autouse=True)
def clean():
    with engine().begin() as c:
        tables = [t.name for t in reversed(Base.metadata.sorted_tables)]
        if PG:
            c.execute(text("TRUNCATE " + ", ".join(tables) + " RESTART IDENTITY CASCADE"))
        else:
            for t in tables:
                c.execute(text(f"DELETE FROM {t}"))
    sessions.clear_cache()
    registry.invalidate()
    login_limiter.reset()
    db = new_session()
    registry.ensure_apps(db)
    db.close()
    yield


@pytest.fixture
def client():
    return TestClient(app)


def make_user(username: str, *, role: str = "standard", grants: dict | None = None, must_change: bool = False,
              password: str = PASSWORD, status: str = "active") -> User:
    db = new_session()
    u = User(username=username, full_name=username.title(), platform_role=role, password_hash=hash_password(password),
             must_change_password=must_change, status=status)
    db.add(u)
    db.flush()
    for app_slug, level in (grants or {}).items():
        db.add(AppGrant(user_id=u.id, app_slug=app_slug, level=level))
    db.commit()
    db.close()
    return u


def login(client: TestClient, username: str, password: str = PASSWORD) -> str:
    r = client.post("/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["csrf_token"]


def verify(client: TestClient, uri: str, method: str = "GET", accept: str = "application/json"):
    return client.get("/auth/verify", headers={"X-Forwarded-Uri": uri, "X-Forwarded-Method": method, "Accept": accept},
                      follow_redirects=False)
