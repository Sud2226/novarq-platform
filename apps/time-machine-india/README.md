# TIME MACHINE INDIA — Reels Studio

> *Some Memories Never Get Old. Let's Go Back.*
> Recreate India's 2000–2017 memories, one Instagram Reel at a time.

A working studio that researches, scripts, illustrates, animates, scores, renders, reviews, schedules and publishes nostalgia Reels to an Instagram professional account through Meta's official API.

**Universal studio:** videos, pictures, carousels and stories on any subject. See [docs/STUDIO.md](docs/STUDIO.md).

**Social publishing:** several Instagram accounts, YouTube channels and Facebook Pages from one place. See [docs/SOCIAL_PUBLISHING.md](docs/SOCIAL_PUBLISHING.md).

## What works today (MVP)

| Capability | Status | Engine |
|---|---|---|
| Research database 2000–2017 | ✅ 16 verified facts with source URLs + 24 unverified leads; add/check/verify/reject in the UI | built-in; optional LLM proposals |
| Source checking | ✅ fetches each source URL and checks the claim's key terms appear | built-in |
| Script generation | ✅ hook → time transition → 4–6 memories → emotional beat → engagement → end card | Anthropic, OpenAI or xAI; offline template writer when no key |
| Authenticity guard | ✅ scripts can only cite **verified** facts; every number/year must appear in the cited fact; restricted products blocked; near-duplicates rejected | enforced in code |
| Storyboard | ✅ per-scene palette, camera move, transition, typography, AI image prompt | built-in |
| Scene images | ✅ OpenAI Images (`gpt-image-2`) when keyed; otherwise original procedural illustrations (no logos, no characters) | OpenAI / built-in |
| Animation | ✅ push-in, pull-out, pans, tilt, time-tunnel with year counter, whip/flash/crossfade transitions, film grain, grade, vignette | OpenCV |
| Voiceover | ✅ per-scene TTS, scene timing follows the voice, auto-ducking | ElevenLabs or OpenAI; none without key |
| Music & sound design | ✅ original score synthesised per reel + whooshes, tape rewind, chime; or a licensed track you upload | built-in |
| Render | ✅ MP4 · 1080×1920 · 30 fps · H.264 High · yuv420p · 15-frame GOP · AAC 48 kHz · faststart · 30–60 s, auto-checked | FFmpeg |
| Captions & hashtags | ✅ generated, editable, 2,200-char / 30-tag limits enforced | built-in / LLM |
| Approval workflow | ✅ approval is bound to the exact rendered file; re-render or caption edit voids it; auto-approval only after typed confirmation | built-in |
| Instagram OAuth | ✅ Business Login for Instagram, single-use state, long-lived token encrypted at rest, auto-refresh | Meta |
| Publishing | ✅ container → status polling → publish → permalink; quota check; retries with backoff; full history | Meta Graph API |
| Scheduling & calendar | ✅ IST wall-clock scheduling, per-day cap, weekly slots, optional auto-placement of *approved* reels | Celery beat / dev thread |
| Analytics | ✅ views, reach, likes, comments, shares, saves, engagement rate, follower growth, by series/year/category, weekly report | Instagram Insights API |

A demo reel (S02 · *The Mobile Phone Evolution* · Part 1, *Nokia and keypad phones*) was rendered end-to-end with the built-in engines; see the tests and `docs/TESTING.md`.

### Provider integration status
- **xAI text provider:** integrated into the existing JSON LLM adapter for research proposals and script/caption generation. Configure `XAI_API_KEY`, `XAI_CHAT_MODEL` and `LLM_PROVIDER=xai` (or leave provider on `auto` to use xAI when no higher-priority provider key is configured).
- **xAI video adapter:** the server-side SDK adapter can request a Grok Imagine Video clip and download it to durable local storage. It is not yet connected to the storyboard/image/render stages; the production reel pipeline still uses its deterministic OpenCV/FFmpeg motion renderer. Do not treat it as end-to-end video generation in the studio yet.

### Not built yet (deliberately not faked)
- **Storyboard generation by an LLM:** the storyboard remains deterministic and rule-based; xAI is used by the existing research/script JSON flows.
- **Third-party AI video in the reel pipeline:** provider adapter exists, but per-scene orchestration, async job tracking, clip composition, cost controls and pipeline tests remain before it can replace the local renderer.
- **Instagram API with Instagram Login** (the older `graph.instagram.com` flow). Only Unified Login is implemented; Meta no longer lets new apps set up the older one.
- Separate screens for Voiceover Studio / Video Editor / Image Generator: in the MVP these live inside the **Reel Studio** (per-stage re-run, script editor, storyboard, music picker).

## Quick start (local, no external services)

```bash
# API
cd backend
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt          # needs ffmpeg + libcairo2 on the machine
export APP_SECRET_KEY=$(openssl rand -hex 32)
uvicorn app.main:app --reload --port 8000  # seeds facts + 5 series on first start

# Web studio (new terminal)
cd web
npm install
NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev
```

Open http://localhost:3000 → **Series & Episodes** → *S02 The Mobile Phone Evolution* → **Generate reel**. In ~1 minute the Reel Studio shows the rendered MP4; approve it there or in the **Approval Queue**.

Or with Docker (Postgres, Redis, Celery worker + beat): `cp .env.example .env`, fill it in, then `docker compose up --build`.

## Deploy on Hostinger
A Hostinger **VPS** (KVM 2, Mumbai, *Ubuntu 24.04 with Docker*) runs the whole stack. Clone the repo onto the server and run `bash deploy/hostinger/install.sh`: it brings up HTTPS, Postgres, Redis, the workers and backups. Step by step, from the browser terminal: **`docs/HOSTINGER.md`**.

## Going live on Instagram
1. Set up a Meta app with **Instagram API with Unified Login** → `docs/API_INTEGRATIONS.md`.
2. Give the API a public HTTPS URL and public media storage (S3/R2 or `PUBLIC_MEDIA_BASE_URL`): Meta downloads the MP4 itself.
3. Open **Settings → Integrations → Instagram**. Enter the App ID and Secret (encrypted at rest), validate them, register the redirect URI and
   connect one or more accounts. Pick a default publishing account, then run **Test connection** (it checks the token, each permission and media access with Meta).
4. Approve a reel, then schedule it (IST) or **Publish now**.

Database migrations run automatically at start-up (`backend/app/migrations.py`, additive only). Secrets are redacted from all logs.

## Project layout
```
backend/app
  main.py, config.py, models.py, jobs.py, worker.py, security.py, storage.py
  routers/       system · research · series · reels · publishing · analytics
  services/      scriptwriter · storyboard · pipeline · render · audio · art/procedural
                 instagram · publisher · scheduler · approvals · insights · research
  services/providers/  llm · images · tts · xai_video
  seed/          facts.json (sourced) · series.json
  assets/fonts/  Anton, Montserrat, Anonymous Pro (SIL OFL)
backend/tests    pytest suite (mocked Instagram Graph API + real render)
web/             Next.js 16 studio (dashboard, research, series, reel studio, approvals, calendar, instagram, analytics, settings)
docs/            ENVIRONMENT · API_INTEGRATIONS · DEPLOYMENT · TESTING · CONTENT_POLICY
```
