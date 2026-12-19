from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "development"
    database_url: str = "postgresql+psycopg://leadpilot:leadpilot@localhost:5432/leadpilot"
    redis_url: str = "redis://localhost:6379/0"

    jwt_secret: str = "change-me-in-production-please-32-bytes-min"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 30

    cors_origins: str = "http://localhost:3000,http://localhost:8081,http://localhost:19006"
    max_request_bytes: int = 2_000_000
    login_rate_limit_per_minute: int = 10

    # AI: "anthropic" uses the Claude API (needs ANTHROPIC_API_KEY on the server);
    # "mock" runs a deterministic local copilot so the app works without a key.
    ai_provider: str = "auto"
    anthropic_api_key: str | None = None
    ai_model: str = "claude-opus-5-5"
    ai_effort: str = "medium"
    ai_approval_ttl_hours: int = 48
    ai_input_cost_per_mtok: float = 4.0
    ai_output_cost_per_mtok: float = 20.0

    @property
    def resolved_ai_provider(self) -> str:
        if self.ai_provider == "auto":
            return "anthropic" if self.anthropic_api_key else "mock"
        return self.ai_provider

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
