import os
import sys
import tempfile
from pathlib import Path

import pytest

TMP = Path(tempfile.mkdtemp(prefix="tm-tests-"))
os.environ.update({
    "DATABASE_URL": os.environ.get("TEST_DATABASE_URL", f"sqlite:///{TMP / 'test.db'}"),
    "MEDIA_ROOT": str(TMP / "media"),
    "APP_SECRET_KEY": "test-secret-key-for-token-encryption",
    "INSTAGRAM_APP_ID": "123456",
    "INSTAGRAM_APP_SECRET": "app-secret",
    "INSTAGRAM_LOGIN_CONFIG_ID": "111122223333",
    "PUBLIC_MEDIA_BASE_URL": "https://cdn.example.com/media",
    "INSTAGRAM_CONTAINER_POLL_SECONDS": "0",
    "INSTAGRAM_CONTAINER_TIMEOUT_SECONDS": "5",
    "DISABLE_DEV_TICKER": "1",
    "STUDIO_API_TOKEN": "",
    "ANTHROPIC_API_KEY": "", "OPENAI_API_KEY": "", "XAI_API_KEY": "", "VIDEO_PROVIDER": "none", "ELEVENLABS_API_KEY": "", "REDIS_URL": "", "S3_BUCKET": "",
})
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings  # noqa: E402

get_settings.cache_clear()

from app.db import create_all, init_engine  # noqa: E402
from app.seed.seed import seed  # noqa: E402

init_engine()
if os.environ.get("TEST_DATABASE_URL"):  # shared Postgres test DB: start from an empty schema every run
    from sqlalchemy import text

    from app.db import engine

    with engine().begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
create_all()
seed(verbose=False)


@pytest.fixture
def db():
    from app.db import session_scope

    with session_scope() as s:
        yield s


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c
