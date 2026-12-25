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

- **OpenAI:** `OPENAI_API_KEY`, `OPENAI_IMAGE_MODEL`.
- **xAI / Grok:** `XAI_API_KEY`, `XAI_IMAGE_MODEL`, with `IMAGE_PROVIDER=xai`. `auto` prefers OpenAI when both keys exist. If Grok refuses one picture, that scene uses the built-in illustrator and the stage shows a warning. A rejected key or missing credit stops the reel with the reason.

When no image key is configured, the app uses its built-in procedural illustrator.

## 4. AI video clips

- Set `VIDEO_PROVIDER=xai` and `XAI_API_KEY`. The `video` stage runs after `voice`, when scene lengths are known, and animates scene pictures with Grok Imagine Video, opening scene first.
- `XAI_VIDEO_SECONDS_PER_REEL` (default 6) caps the paid seconds each time the stage runs. Scenes that do not fit keep the built-in camera moves; 60 covers every scene.
- Clips are downloaded at once and kept, so a retry or a new voiceover reuses them when they are long enough. New pictures, or a re-run from `video`, make new clips and cost again.
- If a clip fails, its scene keeps the camera move, no more clips are requested, and the stage shows the reason.
- A clip's own sound is not used: voice and music come from the app's mix.

## 5. Voiceover and music

ElevenLabs voiceover is supported through `ELEVENLABS_API_KEY` and `ELEVENLABS_VOICE_ID`. Original procedural music is used by default. Only upload commercial music when you have a licence that covers Instagram use.

## 6. Production controls

Keep keys server-side only. Use quotas, request timeouts, bounded retries, idempotency, provider-cost logging and an operator approval step before publication. Never auto-verify historical facts or auto-publish a newly generated reel without the configured editorial approval policy.
