from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "NOVARQ AI Workforce"
    environment: str = "development"
    secret_key: str = "change-me-in-production-please-32chars"
    encryption_key: str = ""  # Fernet key; derived from secret_key if empty
    access_token_minutes: int = 720

    database_url: str = "postgresql+psycopg://novarq:novarq@localhost:5432/novarq"
    redis_url: str = "redis://localhost:6379/0"

    # When true, workflows execute inside the API process (no Celery worker needed).
    execution_inline: bool = False

    storage_backend: str = "local"  # local | s3
    storage_path: str = "./data/files"
    storage_encrypt: bool = True
    s3_endpoint: str = "http://localhost:9000"
    s3_bucket: str = "novarq"
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin"

    max_upload_mb: int = 20
    clamav_host: str = ""  # e.g. clamav:3310 enables malware scanning
    clamav_port: int = 3310

    rate_limit_per_minute: int = 300
    auth_rate_limit_per_minute: int = 20

    # Provider-independent LLM (optional). openai-compatible covers OpenAI, Ollama, vLLM, LM Studio, Groq...
    llm_provider: str = ""  # "" | openai_compatible | anthropic
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: str = ""
    llm_model: str = ""

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""

    cors_origins: str = "http://localhost:3000"
    tesseract_cmd: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
