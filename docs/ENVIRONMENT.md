# Environment variables

All variables are read by `backend/app/config.py` (pydantic-settings; a `.env` file in the working directory is also loaded). The web app reads `NEXT_PUBLIC_API_URL` at **build** time.

| Variable | Default | Purpose |
|---|---|---|
| `APP_ENV` | development | `production` makes `STUDIO_API_TOKEN` mandatory |
| `APP_SECRET_KEY` | — | **Required to connect Instagram.** Derives the Fernet key that encrypts tokens |
| `STUDIO_API_TOKEN` | — | Bearer token for the studio API (enter it in Settings) |
| `DATABASE_URL` | SQLite in `backend/data` | `postgresql+psycopg://…` in production |
| `REDIS_URL` | — | Enables Celery; empty = in-process threads |
| `WEB_ORIGIN` | http://localhost:3000 | CORS + where OAuth returns |
| `API_PUBLIC_URL` | http://localhost:8000 | Builds media preview URLs and the OAuth redirect URI |
| `TIMEZONE` | Asia/Kolkata | Default scheduling zone (also editable in Settings) |
| `MEDIA_ROOT` | `backend/data/media` | Local working storage |
| `PUBLIC_MEDIA_BASE_URL` | — | Public HTTPS base serving `MEDIA_ROOT` (alternative to S3) |
| `S3_BUCKET`, `S3_REGION`, `S3_ENDPOINT_URL`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, `S3_PRESIGN_SECONDS` | — | S3-compatible storage |
| `INSTAGRAM_APP_ID`, `INSTAGRAM_APP_SECRET` | — | Meta app (Instagram Login) |
| `INSTAGRAM_API_VERSION` | v26.0 | Graph API version |
| `INSTAGRAM_SCOPES` | basic, content_publish, manage_insights | OAuth scopes |
| `INSTAGRAM_DAILY_POST_CAP` | 50 | App-side rolling 24 h cap |
| `INSTAGRAM_CONTAINER_POLL_SECONDS` / `_TIMEOUT_SECONDS` | 10 / 900 | Container status polling |
| `INSTAGRAM_MEDIA_METRICS` | views,reach,likes,comments,shares,saved,total_interactions | Insights metrics |
| `PUBLISH_MAX_ATTEMPTS` | 3 | Retries for transient errors |
| `LLM_PROVIDER` | auto | auto / anthropic / openai / offline |
| `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL` | —, claude-sonnet-5-5 | |
| `OPENAI_API_KEY`, `OPENAI_TEXT_MODEL` | —, gpt-5.6 | |
| `IMAGE_PROVIDER` | auto | auto / openai / procedural |
| `OPENAI_IMAGE_MODEL`, `OPENAI_IMAGE_SIZE`, `OPENAI_IMAGE_QUALITY` | gpt-image-2, 1024x1536, medium | |
| `TTS_PROVIDER` | auto | auto / elevenlabs / openai / none |
| `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID`, `ELEVENLABS_MODEL_ID` | —, —, eleven_multilingual_v2 | |
| `OPENAI_TTS_MODEL`, `OPENAI_TTS_VOICE` | gpt-4o-mini-tts, coral | Shuts down 6 Jan 2027 |
| `SEED_ON_START` | 1 | Seed facts/series into an empty database |
| `DISABLE_DEV_TICKER` | — | Set to 1 when Celery beat runs the scheduler |
| `NEXT_PUBLIC_API_URL` (web) | http://localhost:8000 | API base for the studio |
