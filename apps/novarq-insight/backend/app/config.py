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
    # NOVARQ platform: set NOVARQ_PLATFORM_APP=insight when this app runs behind the platform gateway.
    # Sign-in then happens on the platform; standalone installs leave it empty.
    platform_app: str = ""
    platform_jwks_url: str = "http://identity:8000/auth/jwks"
    platform_issuer: str = "novarq-platform"
    platform_org_name: str = "NOVARQ"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.storage_dir.mkdir(parents=True, exist_ok=True)
    return s
