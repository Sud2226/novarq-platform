"""Central configuration. Every external service is opt-in via environment variables.

Nothing here pretends a service is configured: `provider_status()` reports exactly
which integrations have credentials and which pipeline engine will be used.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- App ---------------------------------------------------------------
    app_env: str = "development"
    app_secret_key: str = ""  # REQUIRED in production: encrypts OAuth tokens and the Meta app secret at rest
    app_secret_key_previous: str = ""  # set only while rotating APP_SECRET_KEY (old value; decrypt-only)
    studio_api_token: str = ""  # Bearer token for the studio API. Empty = auth disabled (dev only)
    database_url: str = f"sqlite:///{BACKEND_DIR / 'data' / 'timemachine.db'}"
    redis_url: str = ""  # Empty = background jobs run in-process threads (dev mode)
    web_origin: str = "http://localhost:3000"
    api_public_url: str = "http://localhost:8000"  # where Instagram redirects back to
    timezone: str = "Asia/Kolkata"

    # --- NOVARQ platform (empty = standalone, as before) -------------------
    # Path the studio is served under on the platform's domain, e.g. /timemachine.
    app_base_path: str = ""
    # Set to "timemachine" to accept the platform gateway's signed pass instead of the studio token.
    platform_app: str = ""
    platform_jwks_url: str = "http://identity:8000/auth/jwks"
    platform_issuer: str = "novarq-platform"

    # --- Storage -----------------------------------------------------------
    media_root: str = str(BACKEND_DIR / "data" / "media")
    # Public HTTPS base that serves MEDIA_ROOT (e.g. a CDN or tunnel). Instagram must be able to cURL it.
    public_media_base_url: str = ""
    s3_bucket: str = ""
    s3_region: str = "ap-south-1"
    s3_endpoint_url: str = ""  # for MinIO / R2 / other S3-compatible stores
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    s3_presign_seconds: int = 6 * 3600

    # --- LLM (research + scripts) -----------------------------------------
    llm_provider: str = "auto"  # auto | anthropic | openai | offline
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-5-5"
    openai_api_key: str = ""
    openai_text_model: str = "gpt-5.6"

    # --- Images -----------------------------------------------------------
    image_provider: str = "auto"  # auto | openai | procedural
    openai_image_model: str = "gpt-image-2"
    openai_image_size: str = "1024x1536"
    openai_image_quality: str = "medium"

    # --- Voice ------------------------------------------------------------
    tts_provider: str = "auto"  # auto | elevenlabs | openai | none
    elevenlabs_api_key: str = ""
    elevenlabs_voice_id: str = ""
    elevenlabs_model_id: str = "eleven_multilingual_v2"
    openai_tts_model: str = "gpt-4o-mini-tts"
    openai_tts_voice: str = "coral"

    # --- Instagram (Instagram API with Instagram Login) --------------------
    instagram_app_id: str = ""
    instagram_app_secret: str = ""
    instagram_api_version: str = "v26.0"
    instagram_graph_host: str = "https://graph.instagram.com"
    instagram_scopes: str = (
        "instagram_business_basic,instagram_business_content_publish,instagram_business_manage_insights"
    )
    instagram_daily_post_cap: int = 50  # app-side cap; Meta's live quota is also checked before publishing
    instagram_container_poll_seconds: int = 10
    instagram_container_timeout_seconds: int = 900
    instagram_media_metrics: str = "views,reach,likes,comments,shares,saved,total_interactions"
    publish_max_attempts: int = 3

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    @property
    def ig_graph(self) -> str:
        return f"{self.instagram_graph_host.rstrip('/')}/{self.instagram_api_version}"

    @property
    def instagram_redirect_uri(self) -> str:
        return f"{self.api_public_url.rstrip('/')}/api/instagram/callback"

    # ---- resolved engines --------------------------------------------------
    def resolved_llm(self) -> str:
        if self.llm_provider != "auto":
            return self.llm_provider
        if self.anthropic_api_key:
            return "anthropic"
        if self.openai_api_key:
            return "openai"
        return "offline"

    def resolved_images(self) -> str:
        if self.image_provider != "auto":
            return self.image_provider
        return "openai" if self.openai_api_key else "procedural"

    def resolved_tts(self) -> str:
        if self.tts_provider != "auto":
            return self.tts_provider
        if self.elevenlabs_api_key and self.elevenlabs_voice_id:
            return "elevenlabs"
        if self.openai_api_key:
            return "openai"
        return "none"


@lru_cache
def get_settings() -> Settings:
    return Settings()


def provider_status(s: Settings | None = None) -> dict:
    """Honest report of what is and isn't configured. Shown in the Settings screen."""
    s = s or get_settings()
    llm, img, tts = s.resolved_llm(), s.resolved_images(), s.resolved_tts()
    warnings: list[str] = []
    if not s.app_secret_key:
        warnings.append("APP_SECRET_KEY is empty: Instagram tokens cannot be stored. Set it before connecting.")
    if not s.studio_api_token:
        warnings.append("STUDIO_API_TOKEN is empty: the studio API is unauthenticated (fine locally, never in production).")
    if not s.redis_url:
        warnings.append("REDIS_URL is empty: jobs run in in-process threads. Use Redis + Celery workers in production.")
    if not (s.s3_bucket or s.public_media_base_url):
        warnings.append("No public media URL: Instagram cannot fetch rendered videos until S3 or PUBLIC_MEDIA_BASE_URL is set.")
    if llm == "offline":
        warnings.append("No LLM key: scripts use the offline template writer (verified facts only, less varied).")
    if img == "procedural":
        warnings.append("No image API key: scenes use the built-in procedural illustrator.")
    if tts == "none":
        warnings.append("No TTS key: reels render without voiceover (on-screen text + music).")
    if tts == "openai":
        warnings.append("OpenAI's /v1/audio/speech TTS models are scheduled to shut down on 6 Jan 2027; prefer ElevenLabs.")
    return {
        "llm": {"engine": llm, "model": s.anthropic_model if llm == "anthropic" else s.openai_text_model if llm == "openai" else None},
        "images": {"engine": img, "model": s.openai_image_model if img == "openai" else None},
        "tts": {"engine": tts},
        "motion": {"engine": "builtin-camera", "note": "Ken Burns / parallax camera moves rendered locally with OpenCV."},
        "music": {"engine": "procedural-original", "note": "Original music synthesised per reel; licensed tracks can be uploaded."},
        "instagram": {
            "configured": bool(s.instagram_app_id and s.instagram_app_secret and s.app_secret_key),
            "api_version": s.instagram_api_version,
            "redirect_uri": s.instagram_redirect_uri,
            "scopes": s.instagram_scopes.split(","),
        },
        "storage": {"engine": "s3" if s.s3_bucket else "local", "public": bool(s.s3_bucket or s.public_media_base_url)},
        "jobs": {"engine": "celery" if s.redis_url else "threads"},
        "warnings": warnings,
    }
