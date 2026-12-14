from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="NOVARQ_", env_file=".env", extra="ignore")

    app_name: str = "NOVARQ INSIGHT"
    environment: str = "development"
    # SQLite works out of the box for local dev; use PostgreSQL in Docker/production.
    database_url: str = f"sqlite:///{BASE_DIR / 'novarq.db'}"
    storage_dir: Path = BASE_DIR / "storage"
    secret_key: str = "change-me-in-production-please-32b"
    access_token_minutes: int = 60 * 12
    max_upload_mb: int = 50
    cors_origins: str = "http://localhost:5173,http://localhost:3000,http://localhost:8080"
    rate_limit_per_minute: int = 600
    seed_demo: bool = False


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.storage_dir.mkdir(parents=True, exist_ok=True)
    return s
