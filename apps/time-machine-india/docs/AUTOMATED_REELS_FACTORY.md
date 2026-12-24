# Time Machine India — Reels automation implementation blueprint

## Product objective
Turn the existing Time Machine India app into an evidence-led production line for sequential 30–45 second vertical Instagram Reels covering Mumbai and Indian youth/pop-culture memories from 2000 through 2017.

This is an implementation plan for the existing application under `apps/time-machine-india`, not a new standalone app. Preserve the NOVARQ platform's shared identity/gateway boundaries.

## Current repository baseline (inspected)
The app already includes:
- Research database with candidate/source-checked/verified/rejected fact states.
- Source URL checks and human verification.
- Series/episode model, script generation, originality checks and fact citations.
- Storyboard, procedural illustrations, OpenCV motion, FFmpeg render, audio, captions and hashtags.
- Review/approval tied to a precise video render, Instagram Unified Login OAuth, token encryption, scheduling, publishing and Insights.
- AI provider settings for OpenAI text/images and ElevenLabs TTS.
- Current product README: `apps/time-machine-india/README.md`.

The README explicitly says third-party AI video generation is not yet implemented. Do not represent it as a working production feature until integrated and tested.

## Target experience
An operator selects:
- Era/year range: 2000–2017
- Geography: Mumbai / Maharashtra / India / global trend adopted in India
- Audience perspective: school memories (non-identifying, safe), college, young adults, family/everyday life
- Theme: gadgets, games, cyber cafes, school routines, fashion, travel, food, TV, music culture, local transport, festivals, slang and social habits
- Language: Indian English, Hindi, Hinglish or Marathi
- Series mode: one-year-per-episode, theme arc, decade recap
- Episode count and cadence
- Publishing mode: draft only, approval required (default), or explicitly enabled pre-approved schedule

The system plans connected episodes with a canonical episode manifest, not isolated scripts.

## Sequential content model
Each episode stores:
- Series ID, sequence number, year(s), theme, episode objective, preceding/next episode IDs.
- Audience and region scope.
- Verified Fact IDs + source snapshots.
- Script version, storyboard version, visual asset IDs, voice asset ID, final render ID.
- Runtime target (30–45 sec), target speech rate, caption, cover prompt and hashtag set.
- Continuity notes, callbacks and prohibited repeated hooks.
- Review status, approval actor/time, render hash and publishing state.

A subsequent episode must not be auto-generated using unverified candidate facts. The existing FactStatus verified guard must remain authoritative.

## End-to-end pipeline
1. Discover topics and source candidates for year/category/scope.
2. Store source URLs, publisher, publication date, event date, retrieved date, claim, confidence and scope.
3. Source validation checks reachability and claim support; a human editor verifies facts. LLM output is always candidate, never auto-verified.
4. Series planner creates episodes and callbacks, checks duplicate topics/hooks and year coverage.
5. Script writer generates a hook, time transition, 4–6 memory beats, emotional beat, engagement prompt and next-episode teaser.
6. Script validator checks every factual claim against cited verified facts, region scope, numerical statements, copyright, safety, runtime and near-duplicate content.
7. Storyboard planner outputs shot durations, composition, camera movement, transitions, visual prompts, caption timing and asset requirements.
8. Generate original visuals and/or illustrative AI video shots. Use current supported provider adapters; make provider, model, duration, resolution and cost configurable.
9. Generate voiceover in the selected language/accent and create an original instrumental score/SFX. Do not use commercial songs unless there is documented permission/licence.
10. Render a 9:16 video at 1080x1920, 30fps, H.264, AAC; hard-validate runtime 30–45 sec, audio/video sync, captions safe-area and file readability.
11. Run quality checks: missing assets, duration, black frames, silent/peaking audio, caption overflow, spelling, factual citations, repeated hook, visual artefacts, rights/safety review.
12. Create preview, caption, hashtags, cover and source notes.
13. Require explicit human approval before scheduling/publishing by default. Approval binds to exact render hash and caption version; any edit invalidates approval.
14. Publish through official Instagram API after account permission and media-hosting checks; poll processing status and retain permalink/error.
15. Import eligible Insights metrics and use them to advise future hooks/topics, never to invent historical facts.

## 30–45 second editorial format
Target 35–40 seconds, about 80–100 spoken words at an intelligible pace:
- 0–3s: recognisable hook
- 3–6s: year/era transition
- 6–26s: 4–5 fast memory scenes
- 26–33s: emotional callback
- 33–38s: question / audience participation
- 38–40s: next episode tease + series mark

The existing validator currently permits 30–60 seconds. Tighten the product target to 30–45 seconds, but preserve configurable tolerances and tests. Compute actual runtime from rendered media and voice audio, not word-count estimate alone.

## Content taxonomy: Mumbai / India 2000–2017
Create content streams with distinct evidence standards:
- Mobile phone evolution: keypad, missed calls, ringtone culture, prepaid recharge, SMS, Bluetooth, QWERTY, touchscreens, 3G/4G.
- Internet life: cyber cafes, dial-up/broadband, email IDs, chat, early social networking.
- Games: mobile games, PC cafés, console culture, LAN play; avoid copying game footage, logos, characters or protected soundtracks.
- School memories: uniforms, school bags, tiffins, bus/train commute, notebooks, recess, tuition, exams, summer holidays; portray fictional composite scenes, not real children or identifying details.
- College/young adult life: hangouts, local trains, photocopy shops, college festivals, first jobs, early social networks.
- Fashion and personal tech: period silhouettes, accessories, cameras, music players, generic devices.
- Mumbai everyday life: local trains, BEST buses, taxis, neighbourhood shops, malls, vada pav stalls, Marine Drive, monsoon routines, bridges and metro milestones.
- Entertainment: television viewing routines, multiplexes, countdown shows and media habits. Reference titles only as factual context; do not reuse copyrighted dialogue/music/characters.
- Family and social rituals: landline calls, shared television, photo albums, birthday parties, festivals, neighbourhood friendships.

Do not label a global product launch as a Mumbai trend unless there is local evidence. Scope is explicit: mumbai, national, regional, international_in_india, global.

## Research and source policy
- Prefer contemporaneous Indian newspaper coverage, government/regulator releases, company announcements, survey reports, archived publications, credible books and oral-history material with permissions.
- Store publication date separately from event date.
- Two independent sources for material quantitative claims where feasible.
- For Mumbai claims, at least one Mumbai-specific source.
- The current source checker checks keywords and URL reachability only; that does NOT establish truth. Keep human verification mandatory and improve source-check UX to communicate this limitation.
- Avoid unsupported phrases such as “everyone”, “the most popular”, “all students”, “the whole city”.
- Treat memories submitted by the audience as anecdotal unless independently sourced.
- AI-proposed facts remain candidate pending editor verification.

## Current illustrative research leads (not auto-verified)
- TCS 2013–14 survey reporting adolescent social networking and device habits; source: https://www.tcs.com/who-we-are/newsroom/press-release/urban-teenagers-hyper-connected-smart-phones
- TCS 2016 Mumbai Gen Z survey; source: https://www.tcs.com/who-we-are/newsroom/press-release/ten-things-to-know-about-mumbai-generation-z
- Contemporary Mumbai coverage of college mobile phone uptake (2003); source: https://timesofindia.indiatimes.com/ringing-rage/articleshow/85408.cms
- Mumbai cyber café reporting (2005); source: https://m.rediff.com/news/2005/nov/22slide1.htm
- Contemporary Mumbai report on cybercafés (2009); source: https://timesofindia.indiatimes.com/city/mumbai/for-city-kids-its-life-on-the-broadband/articleshow/4835704.cms
These should be imported as candidate research records for the appropriate claims and verified before use in scripts.

## AI provider architecture
Keep provider adapters behind a common interface:
- Text/script/research: OpenAI Responses API preferred for new OpenAI integrations; retain a backward-compatible adapter if needed. Provider/model selection configurable at code and admin config level.
- Image generation: OpenAI Image API / Responses image tool, with an original procedural fallback.
- Video generation: provider interface supporting prompt-to-video and image-to-video, with per-shot duration. Existing README says this is a future integration, not complete.
- Voice: ElevenLabs or OpenAI TTS, selectable by language and voice.
- Music/SFX: original generated music/SFX or properly licensed uploads.
- Rendering: FFmpeg/OpenCV remains final deterministic composition and compliance gate.

Every provider call should:
- Use server-side credentials only, never expose secrets to browser bundles.
- Have timeouts, bounded retries, idempotency keys, structured errors, usage/cost metadata and audit records.
- Enforce monthly budget and per-run cost ceiling.
- Support local/mock adapters for automated tests.
- Be configured using environment variables; do not commit real API keys.

## OpenAI adapter upgrade
Current file: `backend/app/services/providers/llm.py`.
It currently uses Chat Completions JSON mode. For new development, add a Responses API adapter with structured output validation, explicit timeout handling, redaction and tests. Preserve old adapter temporarily behind `OPENAI_API_MODE=responses|chat_completions`. Do not claim the model string in the current example environment is supported without checking current API model availability in the deployed account.

## Video generation integration
Create `backend/app/services/providers/video.py`:
- Provider protocol: `generate_shot(prompt, duration_seconds, aspect_ratio, seed, reference_assets)`.
- Normalized output: provider, model, asset URI, duration, dimensions, content type, usage/cost, generation ID.
- Initial adapters can be feature-flagged and mocked in CI.
- Check provider model availability and supported durations at runtime.
- Generate multiple short clips (e.g. 4–8 seconds) and edit/sequence via the existing renderer; do not assume one generative call outputs a final 35–40s Reel.
- If provider plan or quota does not support generation, fail gracefully to the existing original illustration + motion engine.
- Never use a provider preview URL as permanent media storage; ingest/copy to app-controlled object storage.
- Do not use external video generation as a prerequisite for basic pipeline operation.

## Publishing integration and guardrails
- Use official Meta Instagram APIs for eligible professional accounts only.
- Keep OAuth tokens encrypted at rest, refresh and permission checks.
- Public HTTPS media URL is required for Instagram to fetch video.
- Enforce media format/duration specs and account publishing quota.
- Default to draft + manual approval. No surprise automatic publishing.
- The scheduling service may place only approved render/caption versions.
- Maintain a complete audit log for generation, edits, approvals, scheduling and publication.
- Provide clear UI for disconnected account, missing permissions, expired token, invalid media URL and failed publish.

## UX additions
Add a “Series Factory” wizard:
- Step 1: choose years, geography, audience perspective, categories, language, number of episodes.
- Step 2: preview an episode calendar and series arc.
- Step 3: research source candidates and verify.
- Step 4: generate scripts in sequence and inspect fact citations.
- Step 5: storyboard + visual/voice generation with budget estimate.
- Step 6: render and quality review.
- Step 7: approval queue and publishing calendar.

Add batch controls:
- Generate plan only.
- Generate scripts for selected episodes.
- Generate all assets for selected episodes.
- Render selected episodes.
- Queue only approved content.
- Pause/cancel batch and retry failed stages.
Show per-episode stage status, provider, cost, warnings, errors and retry controls.

## Configuration
Add example variables only (no secrets):
```env
OPENAI_API_MODE=responses
OPENAI_TEXT_MODEL=
OPENAI_IMAGE_MODEL=
VIDEO_PROVIDER=disabled
VIDEO_MODEL=
VIDEO_MAX_SHOT_SECONDS=8
VIDEO_BUDGET_PER_REEL_INR=
AI_MONTHLY_BUDGET_INR=
REEL_TARGET_MIN_SECONDS=30
REEL_TARGET_MAX_SECONDS=45
REEL_DEFAULT_LANGUAGE=en-IN
REEL_DEFAULT_REGION=mumbai
REEL_APPROVAL_REQUIRED=true
```
Keep secrets in deployment environment/secret manager. Do not add secrets to Git.

## Tests / acceptance criteria
1. A 2000–2017 series plan has no year gaps when configured as one episode per year, and no duplicate episode numbers.
2. Mumbai-only facts are required for any Mumbai-specific factual statement; national/global facts retain correct scope.
3. Candidate/unverified/rejected facts cannot be used by script generation.
4. Script factual numbers and dates resolve to cited facts.
5. Every episode has distinct hook/narration and continuity metadata.
6. Scripts hit 30–45 sec based on rendered audio/video duration.
7. Generated assets have rights/provenance metadata and do not contain protected characters/logos/music.
8. Failed video generation uses the deterministic renderer fallback without losing scripts/storyboard.
9. Render QC verifies 1080x1920, 30 fps, audio codec, duration and playable MP4.
10. Approval is revoked when video hash, caption or hashtags change.
11. No Instagram publishing occurs without eligible account, valid token, public HTTPS asset, explicit approval and schedule/publish action.
12. Integration secrets never appear in API responses, logs, tests or frontend bundles.
13. Batch generation is idempotent, bounded by cost policy and resumable after worker restart.
14. Full CI passes (backend tests, frontend lint/build, deployment smoke tests).

## Implementation sequence
P0: audit existing endpoints/UI/tests; fix runtime target to 30–45 sec; add series planner and episode continuity fields; harden research provenance.
P1: provider abstraction + OpenAI Responses API adapter + configurable prompts; keep existing provider fallback.
P2: visual/voice asset generation and video provider adapters with budget estimation and mocks; connect outputs to storage.
P3: deterministic renderer/QC enhancements; create Series Factory and batch dashboard.
P4: approval, scheduling, Meta API end-to-end tests; analytics feedback loop.
P5: deploy through NOVARQ platform's gateway route, validate `/timemachine/`, and add regression smoke tests. Do not bypass platform auth or expose backend ports directly.
