# AI Trend Intelligence

Finds current topics, scores them, explains them and turns them into content. Lives in `backend/app/trends` and `web/app/trends`; API under `/api/trends` (documented at `/docs`).

## Sources

| Source | Needs | What it gives | Limits |
|---|---|---|---|
| Google Trending Now (public RSS) | nothing | India and Maharashtra searches | About 10 per region, no city feed. Google's Trends API is invitation-only |
| Wikipedia page views | nothing | India's most-read pages, Marathi readers, spikes on the nostalgia watchlist | Daily, 1-2 days behind |
| On this day | nothing | Indian anniversaries 2-4 days ahead | No popularity figures |
| GDELT news | nothing | Number of Indian articles on a topic | One request every 5 seconds. Google News' feed is non-commercial, so it isn't used |
| YouTube Data API | `YOUTUBE_API_KEY` | Popular and recent nostalgia videos | YouTube's policies forbid scores or growth figures made from its data, and storage beyond 30 days: numbers are shown as returned, never scored, and deleted after 29 days |
| Instagram | connected account + Meta's Instagram Public Content Access | Hashtag top posts, public business profiles | 30 hashtags in 7 days. No trending audio, no global Reels chart |
| X | `X_BEARER_TOKEN` (paid) | India and Mumbai trends | |
| Reddit | approved app + contract | Community discussions | Off until `REDDIT_COMMERCIAL_APPROVED=1` |

Pinterest isn't integrated.

## Score

`app/trends/scoring.py` holds the seven weights. Inputs are stored with each score, so it can be recomputed exactly. Every part is marked measured, fixed rule, AI estimate or no data (a neutral 40). Sensitive topics are capped at 39. Results from your own posts add up to 10 points either way, shown separately.

## Trend to reel

A reel needs 4 to 6 verified facts. "Find facts to check" reads the topic's Wikipedia article and keeps only statements whose exact sentence is in it; a person must still verify each one. The reel then uses the normal pipeline and approval. Automatic mode starts reels only from facts a person has already verified.

## Tables

New: `trending_topics`, `trend_sources`, `trend_metrics`, `trend_scores`, `content_ideas` (opportunities and ideas), `content_items` (scripts and drafts), `competitor_profiles`, `competitor_posts`, `tracked_hashtags`, `trend_watch_terms`, `research_schedules`, `research_logs`, `trend_reports`, `trend_settings`, `audit_logs`. Reused: `assets` (generated assets), `publish_jobs` (queue and published posts), `media_insights` (post analytics). Migration 4 adds `episodes.language`, `reels.trend_topic_id` and `reels.predicted_score`.

## Schedules

The existing one-minute tick starts at most one research job at a time, on the render queue, so publishing is never held up. A reel that is rendering finishes first.
