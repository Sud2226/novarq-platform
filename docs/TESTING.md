# Testing & error handling

## Automated tests
```bash
cd backend
pytest -m "not slow"   # 25 tests, ~2 s
pytest -m slow         # renders a real reel end-to-end, ~1 min
```
| Area | What is proven |
|---|---|
| Script engine | offline script is valid; invented numbers rejected; unverified/uncited facts rejected; restricted products blocked; near-duplicates rejected; episodes without ≥4 verified facts refuse to generate; Mumbai series need ≥2 Mumbai-specific facts |
| Render | full pipeline → MP4 1080×1920, 30 fps, H.264/yuv420p, AAC 48 kHz, 30–60 s, cover image, caption + hashtags |
| Approval | can't schedule unapproved reels; caption edit voids approval; re-render (new file) blocks a scheduled publish; publish-now requires explicit confirm; auto-approve requires typed confirmation |
| Publishing (mocked Graph API) | container → polling → publish → permalink; transient 5xx → retry with backoff; container `ERROR` → failed, no retry; request carries `media_type=REELS`, public `video_url`, `is_ai_generated` |
| Scheduling | 19:30 IST stored as 14:00 UTC; per-day cap; due jobs claimed once only |
| OAuth | authorize URL scopes; code → short → long-lived token; token encrypted at rest; `state` is single-use |
| Insights | metrics come from the API, not estimates |
| API | smoke tests for every section; bearer-token auth enforced |

The Instagram tests run against a scripted fake of the Graph API (`tests/helpers.py`), not the real service. The first live publish should follow the manual checklist below.

## First live publish checklist
1. Settings → Integrations shows Instagram as *configured* and storage as *public URL ready*.
2. Connect the account on the Instagram page. Check that its username, type (BUSINESS/CREATOR) and token expiry appear, and that **Check live quota** works.
3. Generate a reel, watch it fully, and open its sources. Approve it.
4. Schedule it 5 minutes ahead. Watch the job go scheduled → publishing → published, and that a permalink appears.
5. The next day, run **Analytics → Refresh insights**.

## Error handling
| Failure | Behaviour |
|---|---|
| Stage error (LLM, image API, TTS, FFmpeg) | the stage is marked `failed` with the message; the reel goes to `failed`; re-run from that stage |
| Script fails validation | LLM retried with feedback, then offline writer (with a warning); if that also fails, the stage fails and lists the reasons |
| Render misses Instagram spec | the render stage fails; approval is impossible until it passes |
| Approval no longer matches the file | publish is blocked (`failed`, not retried) |
| Graph API transient error, rate limit, 5xx | `retry_wait` with backoff of 2, 10 and 30 min (×30 for publishing-limit errors), up to `PUBLISH_MAX_ATTEMPTS` |
| Container `ERROR` | `failed` with Instagram's status message (usually a media-spec problem) |
| Container processing timeout | retried; the container is reused while it's under 23 h old |
| Missing public media URL | `failed` with instructions |
| Worker crash mid-publish | jobs stuck in `publishing` for over 45 min go back to the retry queue |
| Token expiring | refreshed automatically; an expired token blocks publishing with a "reconnect" message |
