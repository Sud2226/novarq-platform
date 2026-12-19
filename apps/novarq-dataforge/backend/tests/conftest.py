import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

_tmp = tempfile.mkdtemp(prefix="novarq-test-")
os.environ["NOVARQ_DATA_DIR"] = _tmp
os.environ["NOVARQ_DATABASE_URL"] = os.getenv("NOVARQ_TEST_DATABASE_URL", f"sqlite:///{_tmp}/test.db")
os.environ["NOVARQ_FRONTEND_DIST"] = f"{_tmp}/nodist"

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = Path(_tmp) / "samples"


@pytest.fixture(scope="session")
def samples() -> Path:
    subprocess.run([sys.executable, str(ROOT / "samples" / "generate_samples.py"), str(SAMPLES), "--customers", "400"], check=True)
    return SAMPLES


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    from app.core import jobs
    from app.main import app

    with TestClient(app) as c:
        jobs.shutdown()  # run jobs inline -> deterministic tests
        yield c
