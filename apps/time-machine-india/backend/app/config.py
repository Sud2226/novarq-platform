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
    app_secret_key: str = ""
    app_secret_key_previous: str = ""
    studio_api_token: str = ""
    database_url: str = f"sqlite:///{BACKEND_DIR / 'data' / 'timemachine.db'}"
    redis_url: str = ""
    web_origin: str = "http://localhost:3000"
    api_public_url: str = "http://localhost:8000"
    timezone: str = "Asia/Kolkata"

    # --- NOVARQ platform (empty = standalone, as before) -------------------
    app_base_path: str = ""
    platform_app: str = ""
    platform_jwks_url: str = "http://identity:8000/auth/jwks"
    platform_issuer: str = "novarq-platform"

    # --- Storage -----------------------------------------------------------
    media_root: str = str(BACKEND_DIR / "data" / "media")
    public_media_base_url: str = ""
    s3_bucket: str = ""
    s3_region: str = "ap-south-1"
    s3_endpoint_url: str = ""
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    s3_presign_seconds: int = 6 * 3600

    # --- LLM (research + scripts) -----------------------------------------
    llm_provider: str = "auto"  # auto | anthropic | openai | xai | offline
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-5-5"
    openai_api_key: str = ""
    openai_text_model: str = "gpt-5.6"
    xai_api_key: str = ""
    xai_chat_model: str = "grok-4.7"
    xai_reasoning_effort: str = "low"  # low | medium | high | xhigh; empty = model default (slow on grok-4.7)
    xai_chat_timeout_seconds: int = 600

    # --- Images -----------------------------------------------------------
    image_provider: str = "auto"  # auto | openai | xai | procedural
    openai_image_model: str = "gpt-image-2"
    openai_image_size: str = "1024x1536"
    openai_image_quality: str = "medium"

    xai_image_model: str = "grok-imagine-image-2.0"
    xai_image_resolution: str = "1k"

    # --- AI video clips (optional; the other scenes keep the local camera moves) ---
    video_provider: str = "none"  # none | xai
    xai_video_model: str = "grok-imagine-video-1.5-lite"
    xai_video_resolution: str = "720p"
    xai_video_aspect_ratio: str = "9:16"
    xai_video_max_duration_seconds: int = 10  # per clip
    xai_video_seconds_per_reel: int = 6  # spending limit: paid seconds per reel, opening scene first

    # --- Voice ------------------------------------------------------------
    tts_provider: str = "auto"  # auto | elevenlabs | openai | none
    elevenlabs_api_key: str = ""
    elevenlabs_voice_id: str = ""
    elevenlabs_model_id: str = "eleven_multilingual_v2"
    openai_tts_model: str = "gpt-4o-mini-tts"
    openai_tts_voice: str = "coral"

    elevenlabs_model_id_marathi: str = "eleven_v3"  # Multilingual v2 does not speak Marathi

    elevenlabs_stt_model: str = "scribe_v2"

    # --- Universal studio --------------------------------------------------
    studio_monthly_budget_usd: float = 0  # 0 = no limit; otherwise paid calls stop at this estimated total
    studio_max_seconds: int = 1800  # long videos are written and rendered in chapters

    # --- Social publishing -------------------------------------------------
    youtube_client_id: str = ""  # Google OAuth client; can also be saved in Settings
    youtube_client_secret: str = ""
    facebook_login_config_id: str = ""  # optional Facebook Login for Business configuration for Pages
    social_accounts_per_user: int = 0  # 0 = no limit
    social_max_attempts: int = 5
    social_max_upload_mb: int = 2000

    # --- AI Trend Intelligence --------------------------------------------
    trends_enabled: bool = True
    trends_google_geos: str = "IN,IN-MH"
    trends_wikipedia_top: int = 60
    trends_news_checks_per_run: int = 8
    trends_ai_calls_per_day: int = 40
    youtube_api_key: str = ""
    trends_youtube_daily_units: int = 3000  # of Google's default 10,000
    trends_youtube_queries: str = "90s kids India nostalgia|old Indian ads|purani yaadein doordarshan|जुन्या आठवणी मराठी"
    x_bearer_token: str = ""
    reddit_client_id: str = ""
    reddit_client_secret: str = ""
    reddit_commercial_approved: bool = False
    trends_subreddits: str = "india,mumbai,bollywood,IndianHistory"

    # --- Instagram (Instagram API with Unified Login) ----------------------
    instagram_app_id: str = ""
    instagram_app_secret: str = ""
    instagram_login_config_id: str = ""  # Unified Login configuration ID (config_id in the dashboard's Login URL)
    instagram_api_version: str = "v26.0"
    instagram_graph_host: str = "https://graph.facebook.com"
    instagram_scopes: str = (
        "instagram_basic,instagram_content_publish,instagram_manage_insights"
    )
    instagram_daily_post_cap: int = 50
    instagram_container_poll_seconds: int = 10
    instagram_container_timeout_seconds: int = 900
    instagram_media_metrics: str = "views,reach,likes,comments,shares,saved,total_interactions,ig_reels_avg_watch_time,ig_reels_video_view_total_time"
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

    def resolved_llm(self) -> str:
        if self.llm_provider != "auto":
            return self.llm_provider
        if self.anthropic_api_key:
            return "anthropic"
        if self.openai_api_key:
            return "openai"
        if self.xai_api_key:
            return "xai"
        return "offline"

    def resolved_images(self) -> str:
        if self.image_provider != "auto":
            return self.image_provider
        if self.openai_api_key:
            return "openai"
        return "xai" if self.xai_api_key else "procedural"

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
    """Honest report of configured integrations and active pipeline engines."""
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
    if llm == "xai" and not s.xai_api_key:
        warnings.append("XAI is selected but XAI_API_KEY is not configured.")
    if img == "procedural":
        warnings.append("No image API key: scenes use the built-in procedural illustrator.")
    if tts == "none":
        warnings.append("No TTS key: reels render without voiceover (on-screen text + music).")
    if tts == "openai":
        warnings.append("OpenAI's /v1/audio/speech TTS models are scheduled to shut down on 6 Jan 2027; prefer ElevenLabs.")
    if img == "xai" and not s.xai_api_key:
        warnings.append("Grok images are selected but XAI_API_KEY is not configured.")
    if s.video_provider == "xai" and not s.xai_api_key:
        warnings.append("XAI video is selected but XAI_API_KEY is not configured.")
    llm_model = {"anthropic": s.anthropic_model, "openai": s.openai_text_model, "xai": s.xai_chat_model}.get(llm)
    return {
        "llm": {"engine": llm, "model": llm_model},
        "images": {"engine": img, "model": {"openai": s.openai_image_model, "xai": s.xai_image_model}.get(img)},
        "video_generation": {
            "provider": s.video_provider,
            "configured": s.video_provider == "xai" and bool(s.xai_api_key),
            "model": s.xai_video_model if s.video_provider == "xai" else None,
            "seconds_per_reel": s.xai_video_seconds_per_reel,
            "note": (f"Up to {s.xai_video_seconds_per_reel}s of AI video per reel, opening scene first; other scenes use camera moves."
                     if s.video_provider == "xai" else "Off: every scene uses the built-in camera moves."),
        },
        "tts": {"engine": tts},
        "motion": {"engine": "builtin-camera", "note": "Ken Burns / parallax camera moves rendered locally with OpenCV."},
        "music": {"engine": "procedural-original", "note": "Original music synthesised per reel; licensed tracks can be uploaded."},
        "instagram": {
            "configured": bool(s.instagram_app_id and s.instagram_app_secret and s.instagram_login_config_id and s.app_secret_key),
            "api_version": s.instagram_api_version,
            "redirect_uri": s.instagram_redirect_uri,
            "scopes": s.instagram_scopes.split(","),
        },
        "storage": {"engine": "s3" if s.s3_bucket else "local", "public": bool(s.s3_bucket or s.public_media_base_url)},
        "jobs": {"engine": "celery" if s.redis_url else "threads"},
        "warnings": warnings,
    }
