"""Identity service settings. Every value can be set with an environment variable of the same name."""
from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "development"
    database_url: str = "postgresql+psycopg://platform:platform@localhost:5432/platform"

    # Public origin of the platform, e.g. https://novarq-ai.tech. Used for redirects and Origin checks.
    public_base_url: str = "http://localhost:8080"
    issuer: str = "novarq-platform"

    # Ed25519 private key (PEM) that signs per-app passes. Required in production.
    signing_key_file: str = ""
    # Previous key, published in the JWKS during a key rotation so in-flight passes still verify.
    signing_key_previous_file: str = ""

    session_idle_minutes: int = 480        # 8 hours without activity ends the session
    session_absolute_hours: int = 168      # 7 days after sign-in, whatever the activity
    session_cache_seconds: int = 30        # how long the gateway check may reuse a session lookup
    assertion_ttl_seconds: int = 60        # lifetime of a signed per-app pass

    cookie_secure: bool = True             # False only for local http development and tests

    login_attempts_per_minute_per_ip: int = 10
    login_failures_before_lock: int = 8
    login_lock_minutes: int = 15
    password_min_length: int = 12

    # Seconds between "last accessed" updates for the same user and app (limits writes on busy pages).
    access_touch_seconds: int = 60
    app_probe_timeout_seconds: float = 3.0

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def cookie_name(self) -> str:
        # The __Host- prefix makes browsers refuse the cookie unless it is Secure, host-only and path=/.
        return "__Host-nvq_session" if self.cookie_secure else "nvq_session"

    @property
    def public_origins(self) -> set[str]:
        """PUBLIC_BASE_URL may list several addresses, comma-separated (e.g. the domain and the server name)."""
        return {u.strip().rstrip("/") for u in self.public_base_url.split(",") if u.strip()}


@lru_cache
def get_settings() -> Settings:
    return Settings()
