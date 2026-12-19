# External services: what needs configuring

Nothing below is required to generate and render reels locally. Every integration switches on only when its credentials are present, and **Settings → Integrations** shows exactly which engine each stage is using.

## 1. Instagram (required to publish)

**Product:** Instagram API with Instagram Login (Business Login for Instagram), host `graph.instagram.com`, default version `v26.0` (`INSTAGRAM_API_VERSION`).

**Account:** an Instagram **Business or Creator** (professional) account.

**Meta app setup**
1. In developers.facebook.com create an app, add the **Instagram** product, and choose *API setup with Instagram login*.
2. Copy the **Instagram app ID** and **Instagram app secret** into `INSTAGRAM_APP_ID` and `INSTAGRAM_APP_SECRET`.
3. Add the OAuth redirect URI `<API_PUBLIC_URL>/api/instagram/callback`. It must match exactly; the Instagram page in the studio shows it.
4. Permissions requested (`INSTAGRAM_SCOPES`):
   - `instagram_business_basic`: profile, media
   - `instagram_business_content_publish`: publishing
   - `instagram_business_manage_insights`: analytics; can be removed if you don't need insights
5. While the app is in development, add the publishing account as an app role or tester. To let accounts you don't manage connect, submit the permissions for **Advanced Access / App Review**.
6. Set `APP_SECRET_KEY`. Tokens are Fernet-encrypted with it. The app never asks for or stores Instagram passwords.

**How the studio publishes**
- `POST /{ig_id}/media` with `media_type=REELS`, `video_url`, `caption` (caption + hashtags, max 2,200 chars), `share_to_feed`, `cover_url`, and `is_ai_generated=true` (Instagram's AI-info label; toggle it in Settings).
- It polls `GET /{container_id}?fields=status_code,status` until the status is `FINISHED`. `ERROR` fails the job; `EXPIRED` recreates the container on retry. Containers expire after 24 h.
- `POST /{ig_id}/media_publish` then `GET /{media_id}?fields=permalink`.
- Before publishing it checks `GET /{ig_id}/content_publishing_limit` and an app-side cap (`INSTAGRAM_DAILY_POST_CAP`, default 50). Meta's docs quote both 50 and 100 posts per rolling 24 h; the live endpoint is authoritative.
- **Video URL:** Meta downloads the file from `video_url`, so it must be public HTTPS. Use `S3_BUCKET` (presigned URLs) or `PUBLIC_MEDIA_BASE_URL`.
- **Scheduling:** the API has no native scheduling, so the studio's scheduler (Celery beat, or the dev thread) publishes at the chosen IST time.
- **Insights:** `GET /{media_id}/insights?metric=views,reach,likes,comments,shares,saved,total_interactions`. If one metric is rejected, the rest are fetched one by one. `plays` and `impressions` were deprecated in 2025 and are not used.
- **Tokens:** long-lived tokens last 60 days. They are refreshed automatically when they're within 10 days of expiry and at least 24 h old.

## 2. LLM for scripts and research (optional)
- **Anthropic:** `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL` (default `claude-sonnet-5-5`), via the Messages API.
- **OpenAI:** `OPENAI_API_KEY`, `OPENAI_TEXT_MODEL`, via Chat Completions with a JSON response.
- LLM drafts go through the same validator as everything else. The writer makes two attempts with feedback; if both fail validation, it falls back to the offline writer and records a warning on the reel.
- AI research proposals always arrive as **candidates** with source URLs. An editor has to check the sources and verify them before scripts can use them.

## 3. Scene images (optional)
- **OpenAI Images:** `OPENAI_API_KEY`, `OPENAI_IMAGE_MODEL` (default `gpt-image-2`; `gpt-image-1` was shut down on 23 Oct 2026), `OPENAI_IMAGE_SIZE` (default `1024x1536`, cropped to 9:16).
- Every prompt carries a style block that forbids text, logos, brand marks, real people's likenesses, copyrighted characters and restricted products.

## 4. Voiceover (optional)
- **ElevenLabs (recommended):** `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID`, `ELEVENLABS_MODEL_ID` (default `eleven_multilingual_v2`). Pick an Indian-English voice in your ElevenLabs library.
- **OpenAI speech:** `gpt-4o-mini-tts`. OpenAI has announced that its `/v1/audio/speech` models shut down on **6 January 2027**, so use ElevenLabs for anything long-term.

## 5. Music
Each reel gets an original score synthesised in code by default. To use a licensed track, upload it under **Settings → Licensed music library** with its licence details, pick it in the Reel Studio, and re-run from *render*. Don't upload commercial songs or TV theme music without a licence that covers Instagram use.

## 6. Storage
`S3_BUCKET`, `S3_REGION`, optionally `S3_ENDPOINT_URL` (Cloudflare R2, MinIO), plus access keys. Objects are uploaded after each stage, and Instagram gets presigned URLs (`S3_PRESIGN_SECONDS`, default 6 h).
