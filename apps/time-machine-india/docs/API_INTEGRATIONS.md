# External services: what needs configuring

Nothing below is required to generate and render reels locally. Every integration switches on only when its credentials are present, and **Settings → Integrations** reports the configured engines.

## 1. Instagram (required to publish)

The app uses Instagram API with Unified Login (`graph.facebook.com`) for Business or Creator accounts. Configure the App ID and App secret from *App settings → Basic*, the Unified Login Configuration ID (`config_id` in the dashboard's Login URL), the exact callback URI shown in Settings, and the required publishing permissions. Keep `APP_SECRET_KEY` configured so OAuth tokens are encrypted at rest.

The renderer stores MP4 media locally or in S3-compatible storage. Meta must be able to fetch the final MP4 over public HTTPS. Use S3/R2 or `PUBLIC_MEDIA_BASE_URL`.

## 2. Text generation and research

- **Anthropic:** `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`.
- **OpenAI:** `OPENAI_API_KEY`, `OPENAI_TEXT_MODEL`.
- **xAI / Grok:** `XAI_API_KEY`, `XAI_CHAT_MODEL` (default `grok-4.7`), with `LLM_PROVIDER=xai` or `auto`.

The existing research proposal and script-writing flows call a common JSON LLM adapter. Selecting xAI routes those calls through the official `xai-sdk` Python client. It returns JSON for the app's existing parsers and validators. Research proposals remain candidate facts; URLs and claims must be checked and manually verified before scripts may use them. Do not treat model-generated source links as proof.

The existing storyboard is deterministic/rule-based. Captions are produced through the existing script/LLM flow; there is not yet a separate conversational content-planning chat UI.

## 3. Scene images

OpenAI Images is available through `OPENAI_API_KEY` and `OPENAI_IMAGE_MODEL`. When no image key is configured, the app uses its built-in procedural illustrator.

## 4. AI video generation (provider adapter)

- **xAI Grok Imagine Video:** set `VIDEO_PROVIDER=xai`, `XAI_API_KEY`, and optionally `XAI_VIDEO_MODEL`, `XAI_VIDEO_RESOLUTION`, `XAI_VIDEO_ASPECT_RATIO`.
- The server-side adapter at `backend/app/services/providers/xai_video.py` calls the xAI Python SDK and can download the generated asset to a caller-selected media path.
- The existing production pipeline still uses its OpenCV/FFmpeg camera-motion renderer. The video adapter is not yet wired into storyboard scene generation or the render stage; do not describe video generation as end-to-end enabled in the studio until that pipeline work and integration tests are completed.
- Limit each request to `XAI_VIDEO_MAX_DURATION_SECONDS` (default 10 seconds). Generated provider URLs may be temporary; download the output promptly to durable storage.

## 5. Voiceover and music

ElevenLabs voiceover is supported through `ELEVENLABS_API_KEY` and `ELEVENLABS_VOICE_ID`. Original procedural music is used by default. Only upload commercial music when you have a licence that covers Instagram use.

## 6. Production controls

Keep keys server-side only. Use quotas, request timeouts, bounded retries, idempotency, provider-cost logging and an operator approval step before publication. Never auto-verify historical facts or auto-publish a newly generated reel without the configured editorial approval policy.
