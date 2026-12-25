# Social publishing

Several Instagram accounts, YouTube channels and Facebook Pages, managed from one place. Uses only official APIs. Platform rules below were checked in the official documentation in December 2026.

## Flow
Choose content → accounts → text and look per account → when → review and confirm → background publishing → results.

`publications` holds the content. Each destination is a row in `publication_targets` with its own text, time, status, retries and result, so one failure never affects another.

| Status | Meaning |
|---|---|
| draft, scheduled, queued | waiting |
| uploading, processing | the platform is receiving or preparing it |
| published, cancelled | finished |
| failed | tried and stopped; the reason is shown |
| needs_reauth | the account has to be signed in again, then "Try again" |

## Code
| Part | File |
|---|---|
| Tables | `app/social/models.py` |
| Who may see and use what | `app/social/access.py` |
| What each platform accepts | `app/social/platforms.py` |
| Platform adapters | `app/social/adapters/{instagram,youtube,facebook}.py` behind `base.Adapter` |
| Publishing engine and scheduler tick | `app/social/engine.py` |
| Posts, checks, duplicates, queue times | `app/social/service.py` |
| Text per platform | `app/social/adapt.py` |
| Numbers, AI manager and weekly report | `app/social/stats.py`, `manager.py` |
| Large uploads, other shapes | `app/social/ingest.py` |
| API | `app/social/router.py` (`/api/social/*`) |

New platform: write an adapter, add its rules to `platforms.py`, list it in `adapters/__init__.py`.

| Asked for | Table |
|---|---|
| SocialPlatforms, PlatformIntegrationSettings | `platforms.py`, `social_apps` (and `integration_settings` for Meta) |
| ConnectedAccounts, OAuthCredentials, SocialAccountPermissions | `social_accounts`. Instagram tokens stay in `instagram_accounts` |
| ContentPublications, PlatformMediaAssets | `publications`, `studio_media` |
| PublishingJobs, Destinations, Schedules, Queue | `publication_targets` |
| PublishingLogs | `publication_logs` |
| AccountAnalytics, ContentPerformance | `social_account_stats`, `publication_stats` |

## Never posting twice
- One worker claims a destination in the database; a second one can't.
- Progress is stored before each step. YouTube uploads resume and ask how much arrived. Instagram containers and Facebook Reel ids can be posted only once.
- Where the platform has no such safeguard (Facebook photos, albums and videos), a lost answer stops the post and asks a person to look first.
- The same files to the same account need an extra confirmation.

## Accounts and people
- An account belongs to the person who connected it. Others can't see it unless it is shared with the team. Instagram accounts connected before this version, or from Settings, are shared, as they were.
- Tokens are encrypted with `APP_SECRET_KEY` and never sent to the browser. No passwords are handled.
- Sign-ins are single use, last 15 minutes and are tied to the person who started them. YouTube also uses PKCE.
- Disconnecting deletes the tokens and cancels planned posts. YouTube numbers are deleted too, as its rules require.

## Setup
Settings → YouTube and Facebook shows the exact steps and redirect addresses for the domain in use. If the app is used on two domains, add both addresses at Google and Meta.

**Google:** enable YouTube Data API v3 and YouTube Analytics API, create a web OAuth client, and publish the app. In "Testing", sign-ins end after 7 days. Scopes: `youtube.upload`, `youtube.readonly`, `yt-analytics.readonly`. Default quota: 100 uploads a day per Google project.

**Meta:** the existing Instagram app, plus `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`, `read_insights`. People with a role in the app can connect at once; others need App Review.

## Platform limits
| | |
|---|---|
| Instagram | Business and Creator accounts only. JPEG pictures. Reels 3 s to 15 min, carousels 2 to 10 pictures. Posts per day are read from Instagram before each post |
| YouTube | No separate Shorts upload: vertical or square up to 3 minutes counts as a Short. Over 15 minutes and custom thumbnails need a phone-verified channel |
| Facebook | Pages only. Reels 3 to 90 s, 30 a day through the API; longer videos go out as normal videos. The API has no AI label and no cover choice for Reels |
| Numbers | A metric a platform doesn't return is stored as null and shown as "Not provided". Thumbnail impressions and click rate are asked for on YouTube but not documented for every report |

Not built: LinkedIn, X, Pinterest, replies to comments, deleting posts that are online.
