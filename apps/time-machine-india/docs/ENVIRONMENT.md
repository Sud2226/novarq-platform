# Environment variables

All variables are read by `backend/app/config.py` (pydantic-settings; a `.env` file in the working directory is also loaded). The web app reads `NEXT_PUBLIC_API_URL` at build time.

| Variable | Default | Purpose |
|---|---|---|
| `APP_ENV` | development | `production` makes `STUDIO_API_TOKEN` mandatory |
| `APP_SECRET_KEY` | — | Required to connect Instagram; encrypts tokens |
| `STUDIO_API_TOKEN` | — | Bearer token for the studio API |
| `DATABASE_URL` | SQLite | PostgreSQL in production |
| `REDIS_URL` | — | Enables Celery |
| `WEB_ORIGIN` | http://localhost:3000 | CORS + OAuth return |
| `API_PUBLIC_URL` | http://localhost:8000 | Media URLs and OAuth redirect |
| `TIMEZONE` | Asia/Kolkata | Default scheduling zone |
| `MEDIA_ROOT` | backend/data/media | Local working storage |
| `PUBLIC_MEDIA_BASE_URL` | — | Public HTTPS media base, or use S3 |
| `S3_BUCKET`, `S3_REGION`, `S3_ENDPOINT_URL`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY` | — | S3-compatible storage |
| `INSTAGRAM_APP_ID`, `INSTAGRAM_APP_SECRET` | — | Meta app (App settings → Basic) |
| `INSTAGRAM_LOGIN_CONFIG_ID` | — | Unified Login configuration ID |
| `INSTAGRAM_API_VERSION` | v26.0 | Graph API version |
| `INSTAGRAM_SCOPES` | basic, content_publish, manage_insights | OAuth permissions |
| `INSTAGRAM_DAILY_POST_CAP` | 50 | App-side posting cap |
| `LLM_PROVIDER` | auto | auto / anthropic / openai / xai / offline |
| `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL` | —, claude-sonnet-5-5 | Anthropic Messages API |
| `OPENAI_API_KEY`, `OPENAI_TEXT_MODEL` | —, gpt-5.6 | OpenAI Chat Completions |
| `XAI_API_KEY`, `XAI_CHAT_MODEL` | —, grok-4.7 | xAI Python SDK for research/script/caption JSON |
| `XAI_REASONING_EFFORT`, `XAI_CHAT_TIMEOUT_SECONDS` | low, 600 | How long Grok may think, and the longest wait, per script |
| `IMAGE_PROVIDER` | auto | auto / openai / xai / procedural |
| `OPENAI_IMAGE_MODEL`, `OPENAI_IMAGE_SIZE`, `OPENAI_IMAGE_QUALITY` | gpt-image-2, 1024x1536, medium | OpenAI scene images |
| `XAI_IMAGE_MODEL`, `XAI_IMAGE_RESOLUTION` | grok-imagine-image-2.0, 1k | Grok scene images |
| `VIDEO_PROVIDER` | none | none / xai; AI clips for scenes |
| `XAI_VIDEO_SECONDS_PER_REEL` | 6 | Spending limit: paid video seconds per run of the video stage, opening scene first (60 = every scene) |
| `XAI_VIDEO_MODEL` | grok-imagine-video-1.5-lite | xAI video model |
| `XAI_VIDEO_RESOLUTION` | 720p | Requested output resolution |
| `XAI_VIDEO_ASPECT_RATIO` | 9:16 | Requested video aspect ratio |
| `XAI_VIDEO_MAX_DURATION_SECONDS` | 10 | Server-side maximum per generation request |
| `TTS_PROVIDER` | auto | auto / elevenlabs / openai / none |
| `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID`, `ELEVENLABS_MODEL_ID` | — | ElevenLabs voice |
| `OPENAI_TTS_MODEL`, `OPENAI_TTS_VOICE` | gpt-4o-mini-tts, coral | OpenAI TTS |
| `STUDIO_MONTHLY_BUDGET_USD` | 0 | Universal studio: stops paid calls when this month's cost reaches it, by list price. 0 = no limit |
| `STUDIO_MAX_SECONDS` | 1800 | Universal studio: longest video |
| `ELEVENLABS_STT_MODEL` | scribe_v2 | Speech-to-text for uploaded audio |
| `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET` | — | Google OAuth client for YouTube channels; can also be saved in Settings |
| `FACEBOOK_LOGIN_CONFIG_ID` | — | Optional Facebook Login for Business configuration for Pages |
| `SOCIAL_ACCOUNTS_PER_USER` | 0 | Connected accounts per person, 0 = no limit |
| `SOCIAL_MAX_ATTEMPTS`, `SOCIAL_MAX_UPLOAD_MB` | 5, 2000 | Tries per post, largest video upload |
| `TRENDS_ENABLED`, `TRENDS_GOOGLE_GEOS`, `TRENDS_AI_CALLS_PER_DAY` | true, IN,IN-MH, 40 | Trend research switch, regions and daily AI limit |
| `YOUTUBE_API_KEY`, `TRENDS_YOUTUBE_DAILY_UNITS`, `TRENDS_YOUTUBE_QUERIES` | —, 3000, nostalgia searches | YouTube source and its daily budget |
| `X_BEARER_TOKEN` | — | X trends for India and Mumbai (paid API) |
| `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET`, `REDDIT_COMMERCIAL_APPROVED`, `TRENDS_SUBREDDITS` | — | Reddit, only with its approval |
| `ELEVENLABS_MODEL_ID_MARATHI` | eleven_v3 | Voice model used for Marathi |
| `SEED_ON_START` | 1 | Seed empty database |
| `DISABLE_DEV_TICKER` | — | Disable dev scheduler thread when Celery beat runs |
| `NEXT_PUBLIC_API_URL` | http://localhost:8000 | Web API base, build-time |

Never commit a real provider key. Set credentials only in the server-side environment or secret manager.
