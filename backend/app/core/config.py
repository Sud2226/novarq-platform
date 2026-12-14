"""Runtime configuration. Everything is overridable with NOVARQ_* environment variables."""
from __future__ import annotations

import os
from pathlib import Path


class Settings:
    def __init__(self) -> None:
        self.data_dir = Path(os.getenv("NOVARQ_DATA_DIR", Path(__file__).resolve().parents[3] / "var")).resolve()
        # PostgreSQL in production, e.g. postgresql+psycopg://novarq:novarq@localhost:5432/novarq
        self.database_url = os.getenv("NOVARQ_DATABASE_URL", f"sqlite:///{self.data_dir / 'novarq.db'}")
        self.max_upload_mb = int(os.getenv("NOVARQ_MAX_UPLOAD_MB", "2048"))
        self.max_zip_members = int(os.getenv("NOVARQ_MAX_ZIP_MEMBERS", "200"))
        self.max_zip_uncompressed_mb = int(os.getenv("NOVARQ_MAX_ZIP_UNCOMPRESSED_MB", "8192"))
        self.worker_threads = int(os.getenv("NOVARQ_WORKERS", "2"))
        self.max_job_attempts = int(os.getenv("NOVARQ_MAX_JOB_ATTEMPTS", "3"))
        self.frontend_dist = Path(os.getenv("NOVARQ_FRONTEND_DIST", Path(__file__).resolve().parents[3] / "frontend" / "dist"))
        self.default_tenant = os.getenv("NOVARQ_DEFAULT_TENANT", "default")

    @property
    def storage_dir(self) -> Path:
        return self.data_dir / "storage"


settings = Settings()
