# Universal studio

Any subject, from idea to finished video, picture, carousel, story or full package. It lives inside Time Machine India and reuses its sign-in, database, job queue, storage, AI keys, approval queue and Instagram publishing. The nostalgia series workflow is unchanged and sits under "Nostalgia series" in the menu.

## Steps
Idea → format → settings → brief (approve) → research (approve, when facts matter) → story → storyboard → pictures, clips and voice → edit → make the video → preview → download → approval → Instagram.

- Nothing beyond text is paid for before the brief is approved, unless "Make everything automatically" is ticked. Even then it stops for a person to check facts.
- Every paid picture, clip or voice button shows an estimate first. "Generate missing" never repeats finished work.
- Picture generation needs no script: **AI Image Studio** works alone.

## Code
| Part | File |
|---|---|
| Tables | `app/studio/models.py` (created at start; no change to existing tables) |
| Choices shown in menus | `app/studio/catalog.py` |
| Brief, story, scene writing | `app/studio/ai.py` |
| Research with exact-quote checks | `app/studio/research.py` |
| Licensed archive photos | `app/studio/archive.py` |
| Pictures, clips, voices, versions, export, hand-over to approval | `app/studio/service.py` |
| Video and slide rendering | `app/studio/render.py` |
| Uploads and signed links | `app/studio/files.py` |
| Prices, budget, usage | `app/studio/usage.py` |
| Background jobs | `app/studio/jobs.py` |
| API | `app/studio/router.py`; browse it at `/docs` on the API |
| Samples | `app/studio/samples/*.json`: data only, read by nothing else |
| Provider adapters | `app/services/providers/{llm,images,xai_video,tts}.py` |

| Asked for | Table |
|---|---|
| ContentProjects, ContentBriefs, StoryConcepts, Scripts | `StudioProject` (brief, research, story, audio as JSON) |
| StoryboardScenes | `StudioScene` |
| GeneratedImages, GeneratedVideos, VoiceoverAssets, MediaAssets | `StudioMedia` (kind and origin) |
| ContentVersions | `StudioVersion` |
| BrandProfiles / UserCreativePreferences / AIUsageRecords | `BrandProfile` / `CreativePreference` / `AIUsage` |
| RenderingJobs / PublishingJobs | the existing `Job` / `PublishJob` |

## Honesty rules in the code
- A fact counts only if its sentence is found word for word in the article and holds the same numbers.
- A scene with a number that no approved fact contains is flagged.
- Scenes without a generated or uploaded clip are called "camera move on a still picture", everywhere.
- Generated visuals carry a small label by default. Archive photos always carry their credit, also in the caption.
- "Enlarge" is a sharp resize. It adds no detail, and says so.

## Security
- Studio files live under `private/` and are served only through signed links that expire. `/media` refuses that folder. Only a video sent for approval is copied to the public folder, because Instagram has to download it.
- Uploads are recognised by content, decoded and rewritten, which also drops location data. Limits: picture 20 MB, video 150 MB, audio 50 MB, document 10 MB. There is no antivirus scan: files are re-encoded, never executed or served as uploaded.
- One job per project; 150 AI requests per person in 10 minutes; optional monthly budget.

## Spending
Every paid request in the app is a row in `ai_usage`: studio, nostalgia series, trend research and social publishing (`area`). **API spending** shows totals for all time, by month, company, part of the app and service. The provider's own figure is used when it reports one; otherwise the list price in `usage.py`. Requests with no known price are counted but not added. `STUDIO_MONTHLY_BUDGET_USD` still limits only the studio and social publishing.

## Limits
- Lip-sync, cloned voices, AI upscaling and LinkedIn, X or Pinterest posting are not built. Posting to Instagram, YouTube and Facebook: see SOCIAL_PUBLISHING.md.
- Videos over 150 seconds are planned and written in chapters and rendered in parts of about 200 seconds, so memory stays low. Rendering takes about as long as the video plays.
- Voice comes from ElevenLabs or OpenAI. Languages other than English depend on the chosen voice; listen to a sample first.
- Prices in `usage.py` are list prices from December 2026. Update them when a provider changes its own.

## Server
No new service, port, domain or volume. `sudo bash /opt/novarq-platform/deploy/update.sh timemachine` builds and restarts it. The render worker now takes two jobs at once so writing isn't stuck behind a video; videos themselves still render one at a time.
