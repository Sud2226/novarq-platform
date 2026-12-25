"""AI Trend Intelligence with fake sources and a fake AI: collection, scoring, content, facts, reels, schedules, learning, API."""
from __future__ import annotations


from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import delete, func, inspect, select, text

from app import storage
from app.config import get_settings
from app.db import engine, session_scope
from app.models import Episode, Fact, InstagramAccount, Job, MediaInsight, PublishJob, Reel, Series
from app.trends import ai, cards, collect, competitors, content, facts, ideas, learning, reels, schedules, scoring, taxonomy
from app.trends import jobs as tjobs
from app.trends.models import (AuditLog, CompetitorPost, CompetitorProfile, ContentIdea, ContentItem, ResearchLog, ResearchSchedule, TrackedHashtag, TrendingTopic, TrendMetric, TrendReport, TrendScore,
                               TrendSettings, TrendSource, WatchTerm)
from app.trends.sources import SourceError, google_trends, instagram, news, wikipedia, youtube
from app.trends.util import now
from tests.helpers import approve, make_account, make_rendered_reel

RSS = """<?xml version="1.0"?><rss xmlns:ht="https://trends.google.com/trending/rss" version="2.0"><channel><title>Daily</title>
<item><title>ganesh chaturthi 1990s memories</title><ht:approx_traffic>50K+</ht:approx_traffic><pubDate>Fri, 25 Dec 2026 01:00:00 -0800</pubDate>
<ht:news_item><ht:news_item_title>Old Ganpati photos go viral</ht:news_item_title><ht:news_item_url>https://news.example.com/a</ht:news_item_url><ht:news_item_source>Example Times</ht:news_item_source></ht:news_item></item>
<item><title>highway accident nashik</title><ht:approx_traffic>2000+</ht:approx_traffic><pubDate>bad</pubDate></item></channel></rss>"""
ARTICLE = ("Shaktimaan is an Indian television series. The series premiered on DD National in September 1997 and became very popular with children. "
           "It completed 400 episodes in 2005 after a long run on Doordarshan. ") + "Children across India watched it every Sunday. " * 5


class Web:
    """Answers like Google, Wikimedia, YouTube, GDELT and Meta."""

    def __init__(self):
        self.calls, self.fail = [], {}
        self.ig_error = None

    def __call__(self, req: httpx.Request) -> httpx.Response:
        host, path, q = req.url.host, req.url.path, dict(req.url.params)
        self.calls.append(f"{host}{path}")
        for part, status in self.fail.items():
            if part in f"{host}{path}":
                return httpx.Response(status, text="no")
        if host == "trends.google.com":
            return httpx.Response(200, text=RSS)
        if host == "wikimedia.org":
            if "top-per-country" in path:
                return httpx.Response(200, json={"items": [{"country": "IN", "articles": [{"article": "Main_Page", "project": "en.wikipedia", "views_ceil": 9999999, "rank": 1},
                                                                                          {"article": "Sachin_Tendulkar", "project": "en.wikipedia", "views_ceil": 60000, "rank": 2}]}]})
            if "/top/" in path:
                return httpx.Response(200, json={"items": [{"articles": [{"article": "दादा_कोंडके", "views": 900, "rank": 1}, {"article": "विशेष:शोध", "views": 5000, "rank": 2}]}]})
            if "Gold_Spot" in path:
                return httpx.Response(404, json={})
            last = 40000 if "Shaktimaan" in path else 1000
            return httpx.Response(200, json={"items": [{"timestamp": f"{now() - timedelta(days=d):%Y%m%d}00", "views": 1000 if d > 1 else last} for d in range(8, 0, -1)]})
        if "onthisday" in path:
            return httpx.Response(200, json={"events": [{"text": "The Gateway of India in Bombay is opened.", "year": 1924, "pages": [{"titles": {"normalized": "Gateway of India"}, "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/Gateway_of_India"}}}]},
                                                        {"text": "A treaty is signed in Paris.", "year": 1950, "pages": []}]})
        if host == "en.wikipedia.org":
            if q.get("list") == "search":
                return httpx.Response(200, json={"query": {"search": [{"title": "Shaktimaan"}]}})
            return httpx.Response(200, json={"query": {"pages": [{"title": "Shaktimaan", "extract": ARTICLE}]}})
        if host == "www.googleapis.com":
            assert req.headers["x-goog-api-key"] == "yt-key" and "key" not in q
            if path.endswith("/search"):
                return httpx.Response(200, json={"items": [{"id": {"videoId": "v2"}}]})
            vid = q.get("id") or "v1"
            return httpx.Response(200, json={"items": [{"id": vid, "snippet": {"title": f"90s ads compilation {vid}", "channelTitle": "Retro TV", "publishedAt": "2026-12-20T00:00:00Z", "tags": ["90s"]},
                                                        "statistics": {"viewCount": "900000", "likeCount": "100"}, "contentDetails": {"duration": "PT58S"}}]})
        if host == "api.gdeltproject.org":
            if "ganesh" in q["query"]:
                return httpx.Response(200, text="The specified phrase is too short.")
            return httpx.Response(200, json={"articles": [{"url": f"https://n.example.com/{i}", "title": "t", "domain": "n.example.com"} for i in range(7)]})
        if host == "graph.facebook.com":
            if self.ig_error:
                return httpx.Response(400, json={"error": self.ig_error})
            if path.endswith("ig_hashtag_search"):
                return httpx.Response(200, json={"data": [{"id": "77"}]})
            if path.endswith("/top_media"):
                return httpx.Response(200, json={"data": [{"id": "1", "caption": "#90skids #cassette days", "media_type": "VIDEO", "like_count": 900, "comments_count": 100, "permalink": "https://www.instagram.com/p/1/"}]})
            if "business_discovery" in q.get("fields", ""):
                return httpx.Response(200, json={"business_discovery": {"username": "retro", "name": "Retro", "followers_count": 10000, "media_count": 50, "media": {"data": [
                    {"id": f"m{i}", "caption": "Remember Shaktimaan? #90s", "like_count": 100 * i, "comments_count": 5, "media_type": "VIDEO", "media_product_type": "REELS",
                     "timestamp": f"{now() - timedelta(days=i):%Y-%m-%dT%H:%M:%S}+0000", "permalink": f"https://www.instagram.com/reel/{i}/"} for i in range(1, 6)]}}})
        return httpx.Response(404, json={"error": f"unmocked {req.url}"})


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    models = [TrendMetric, TrendSource, TrendScore, ContentIdea, ContentItem, CompetitorPost, CompetitorProfile, TrackedHashtag, WatchTerm, ResearchSchedule, ResearchLog, TrendReport, TrendSettings, AuditLog, TrendingTopic]
    def wipe():
        with session_scope() as s:
            s.execute(delete(Reel).where(Reel.trend_topic_id.is_not(None)))
            s.flush()
            for m in models:
                s.execute(delete(m))
            for f in s.scalars(select(Fact)).all():
                if any(str(t).startswith("trend:") for t in f.tags or []):
                    s.delete(f)
            s.execute(delete(Job).where(Job.kind.like("trends_%")))
    wipe()
    monkeypatch.setattr(wikipedia, "PAUSE", 0)
    monkeypatch.setattr(news, "PAUSE", 0)
    monkeypatch.setattr(get_settings(), "llm_provider", "offline")
    yield
    wipe()


@pytest.fixture
def web(monkeypatch):
    w = Web()
    make = lambda: httpx.Client(transport=httpx.MockTransport(w))  # noqa: E731
    for mod in (collect, competitors, facts):
        monkeypatch.setattr(mod, "http_client", make)
    monkeypatch.setattr("app.trends.router.http_client", make)
    return w


@pytest.fixture
def brain(monkeypatch):
    """A fake AI. Set brain.reply to a function of (system, user)."""
    class B:
        calls = []
        reply = staticmethod(lambda s, u: {})
    b = B()
    b.calls = []
    monkeypatch.setattr(get_settings(), "llm_provider", "xai")
    monkeypatch.setattr(get_settings(), "xai_api_key", "xai-test-key-123")
    def fake(system, user, max_tokens=4000, client=None):
        b.calls.append(user)
        return b.reply(system, user)
    monkeypatch.setattr("app.services.providers.llm.complete_json", fake)
    return b


@pytest.fixture
def inline(monkeypatch):
    """Jobs run at once, in order."""
    from app import jobs

    monkeypatch.setattr(jobs, "dispatch", lambda job_id: jobs.run_job(job_id))


def add(title="Shaktimaan", **kw) -> int:
    from app.trends.sources import Signal

    with session_scope() as s:
        t = collect.upsert(s, Signal(title=title, source="manual", external_id=title, kind="manual", **kw))
        collect.rescore(s, t)
        return t.id


def verified(topic_id: int, n: int = 4) -> list[str]:
    with session_scope() as s:
        for i in range(n):
            s.merge(Fact(id=f"t{topic_id}-{i}", year=1997 + i, category="television", title=f"Fact {i}", headline="SUNDAY TV", claim=f"In {1997 + i} children watched the show every Sunday morning at home.",
                         narration=f"In {1997 + i}, Sunday mornings had one plan.", status="verified", tags=[f"trend:{topic_id}"], sources=[{"url": "https://en.wikipedia.org/wiki/Shaktimaan"}]))
    return [f"t{topic_id}-{i}" for i in range(n)]


# ------------------------------------------------------------------ classification and scoring
@pytest.mark.parametrize("title,category,nostalgia", [("Shaktimaan", "television", True), ("ind vs aus 3rd test", "cricket", False), ("1983 cricket world cup", "cricket", True), ("वडापाव", "maharashtra", False),
                                                      ("90s kids toys", "memories_90s", True), ("quantum computing", "other", False)])
def test_classification(title, category, nostalgia):
    c = taxonomy.classify(title)
    assert (c["category"], c["nostalgia"]) == (category, nostalgia)


def test_sensitive_topics_are_flagged_but_words_inside_words_are_not():
    assert taxonomy.classify("actor dies at 80")["sensitive_reason"] and taxonomy.classify("अपघात पुणे")["sensitive_reason"]
    assert not taxonomy.classify("star wars toys")["sensitive_reason"] and not taxonomy.classify("studies in old Bombay")["sensitive_reason"]


BASE = {"latest": {"google_trends:approx_searches": 50000}, "growth": {"wikipedia:views_daily": 4.0}, "relevance": {"value": 90, "basis": "rule"}, "shareability": {"value": 80, "basis": "ai_estimate"},
        "news_7d": 0, "own_items": 0, "competitor_posts": 0, "sensitive": False}


def test_score_is_reproducible_weighted_and_labelled():
    a, b = scoring.score(BASE), scoring.score(dict(BASE))
    assert a == b and sum(scoring.WEIGHTS.values()) == 100
    assert a["total"] == pytest.approx(sum(p["value"] * p["weight"] / 100 for p in a["parts"]), abs=0.1)
    basis = {p["key"]: p["basis"] for p in a["parts"]}
    assert basis["velocity"] == "measured" and basis["relevance"] == "rule" and basis["shareability"] == "ai_estimate"
    empty = scoring.score({**BASE, "latest": {}, "growth": {}, "news_7d": None})
    assert {p["value"] for p in empty["parts"] if p["basis"] == "not_measured"} == {40}
    assert empty["measured_share"] == 10


def test_bands_growth_and_exclusions():
    assert [scoring.band(x) for x in (90, 89.9, 75, 60, 40, 39.9)] == ["Exceptional opportunity", "High potential", "High potential", "Moderate potential", "Low potential", "Do not prioritise"]
    assert scoring.growth_ratio([5]) is None and scoring.growth_ratio([10, 10, 10, 40]) == 4 and scoring.velocity_score(4) == 100 and scoring.velocity_score(1) == 50
    assert scoring.score({**BASE, "sensitive": True})["total"] <= 39
    yt = {**BASE, "latest": {"youtube:views": 9e9}, "growth": {"youtube:views": 50}}
    assert scoring.score(yt)["total"] == scoring.score({**BASE, "latest": {}, "growth": {}})["total"]  # YouTube is never scored


# ------------------------------------------------------------------ collection
def test_collects_merges_and_scores_real_shapes(web, monkeypatch):
    monkeypatch.setattr(get_settings(), "youtube_api_key", "yt-key")
    res = collect.run_sources()
    assert res["google_trends"] == "4 signals" and res["x"] == "not configured" and res["reddit"] == "not configured" and "signals" in res["wikipedia"] and "signals" in res["youtube"]
    assert collect.rescore_all() > 40
    with session_scope() as s:
        g = s.scalar(select(TrendingTopic).where(TrendingTopic.key == "ganesh chaturthi 1990s memories"))
        assert g.geos == ["IN", "IN-MH"] and g.nostalgia and g.era == "1990s"
        assert s.scalar(select(func.count(TrendSource.id)).where(TrendSource.topic_id == g.id)) == 3  # two regions and one news link
        assert s.scalar(select(TrendMetric.value).where(TrendMetric.topic_id == g.id)) == 50000
        sh = s.scalar(select(TrendingTopic).where(TrendingTopic.key == "shaktimaan"))
        assert ideas.trajectory(s, sh)["ratio"] == 40 and sh.score > g.score - 40
        assert s.scalar(select(TrendingTopic).where(TrendingTopic.key.contains("accident"))).score <= 39
        assert s.scalar(select(TrendingTopic).where(TrendingTopic.key == "दादा कोंडके")).geos == ["LANG-MR"]
        assert not s.scalar(select(TrendingTopic).where(TrendingTopic.key.contains("main page")))
        assert s.scalar(select(TrendingTopic).where(TrendingTopic.kind == "anniversary")).title.startswith("Gateway of India")
        assert "exact article title" in s.scalar(select(WatchTerm.last_error).where(WatchTerm.wiki_title == "Gold Spot"))
        n = s.scalar(select(func.count(TrendScore.id)))
    collect.rescore_all()
    with session_scope() as s:
        assert s.scalar(select(func.count(TrendScore.id))) == n  # same inputs, no new score row
    before = len(web.calls)
    assert set(collect.run_sources().values()) <= {"fresh", "not configured", "error: Connect an Instagram account first (Settings → Integrations → Instagram)"}
    assert len(web.calls) == before  # nothing is fetched again within its interval


def test_one_broken_source_does_not_stop_the_others(web):
    web.fail = {"trends.google.com": 503}
    res = collect.run_sources()
    assert res["google_trends"].startswith("error: Google Trends answered HTTP 503") and "signals" in res["onthisday"]
    with pytest.raises(SourceError):
        google_trends.parse("<!DOCTYPE html><html></html>", "IN", now())


def test_youtube_quota_and_30_day_deletion(web, monkeypatch):
    monkeypatch.setattr(get_settings(), "youtube_api_key", "yt-key")
    monkeypatch.setattr(get_settings(), "trends_youtube_daily_units", 150)
    with session_scope() as s:
        signals, units = youtube.fetch(httpx.Client(transport=httpx.MockTransport(web)), s)
        assert units == 102 and signals[0].data["short"] is True  # one search fits the budget
        t = collect.upsert(s, signals[0])
        for m in s.scalars(select(TrendMetric).where(TrendMetric.topic_id == t.id)).all():
            m.observed_at = now() - timedelta(days=30)
        for x in s.scalars(select(TrendSource).where(TrendSource.topic_id == t.id)).all():
            x.last_seen = now() - timedelta(days=30)
        t.last_seen = now() - timedelta(days=30)
    collect.purge()
    with session_scope() as s:
        assert not s.scalar(select(func.count(TrendMetric.id)).where(TrendMetric.source == "youtube")) and not s.scalar(select(TrendingTopic).where(TrendingTopic.kind == "video"))


def test_news_coverage_feeds_competition(web):
    a, b = add("Shaktimaan"), add("ganesh chaturthi 1990s")
    assert collect.check_news() == 1  # the other got GDELT's plain-text refusal
    with session_scope() as s:
        s1 = collect.rescore(s, s.get(TrendingTopic, a))
        assert next(p for p in s1.parts if p["key"] == "competition")["note"].startswith("7 Indian news articles")
        assert next(p for p in collect.rescore(s, s.get(TrendingTopic, b)).parts if p["key"] == "competition")["basis"] == "not_measured"


# ------------------------------------------------------------------ instagram and competitors
def test_instagram_hashtags_respect_the_weekly_limit_and_explain_missing_approval(web):
    make_account()
    with session_scope() as s:
        for i in range(32):
            s.add(TrackedHashtag(tag=f"tag{i}"))
        s.flush()
        signals, _ = instagram.fetch(httpx.Client(transport=httpx.MockTransport(web)), s)
        s.flush()
        assert len(signals) == 30 and s.scalar(select(func.count(TrackedHashtag.id)).where(TrackedHashtag.last_error.like("Waiting%"))) == 2
        assert signals[0].metrics[0][1] == 1000 and ["cassette", 1] in [list(x) for x in s.scalar(select(TrackedHashtag).where(TrackedHashtag.tag == "tag0")).stats["related"]]
    web.ig_error = {"message": "(#10) Application does not have permission for this action", "code": 10}
    with session_scope() as s, pytest.raises(SourceError, match="Public Content Access"):
        instagram.fetch(httpx.Client(transport=httpx.MockTransport(web)), s)


def test_competitor_analysis_and_gaps(web, client):
    make_account()
    assert client.post("/api/trends/competitors", json={"username": "bad name!"}).status_code == 400
    with session_scope() as s:
        s.add(CompetitorProfile(username="retro"))
    assert competitors.refresh() == 1
    add("Shaktimaan")
    add("Doordarshan logo tune")
    d = client.get("/api/trends/competitors").json()
    c = d["items"][0]
    assert c["posts_per_week"] == 7 and c["formats"][0]["format"] == "REEL" and c["engagement_pct"] == 3.05 and c["categories"][0]["category"] == "Old television serials"
    assert [g["title"] for g in d["gaps"]] == ["Doordarshan logo tune"]


# ------------------------------------------------------------------ AI: estimates, ideas, content, facts
def test_ai_estimates_are_stored_labelled_and_clamped(brain):
    tid = add("Doordarshan")
    brain.reply = lambda s, u: {"topics": [{"id": tid, "relevance": 250, "shareability": "high", "why": "People share clips", "angle": "The tune", "hashtags": ["#DD National", "bad tag!"]}, {"id": 999999, "relevance": 1}]}
    assert ideas.enrich() == 1
    with session_scope() as s:
        t = s.get(TrendingTopic, tid)
        parts = {p["key"]: p for p in s.scalar(select(TrendScore).where(TrendScore.topic_id == tid).order_by(TrendScore.id.desc()).limit(1)).parts}
        assert parts["relevance"]["value"] == 100 and parts["relevance"]["basis"] == "ai_estimate" and parts["shareability"]["basis"] == "rule" and t.enrichment["hashtags"] == ["#DDNational", "#badtag"]


def test_daily_ai_limit(brain, monkeypatch):
    monkeypatch.setattr(get_settings(), "trends_ai_calls_per_day", 1)
    ai.ask("x", "s", "u")
    with pytest.raises(ai.AIUnavailable, match="limit of 1"):
        ai.ask("x", "s", "u")


def test_ideas_work_without_ai_and_with_a_broken_answer(brain):
    add("Doordarshan")
    brain.reply = lambda s, u: {"ideas": "nonsense"}
    assert ideas.opportunities() == 1
    with session_scope() as s:
        i = s.scalar(select(ContentIdea))
        assert i.engine == "rules" and i.angle and i.window["basis"] == "default"
    assert ideas.opportunities() == 0


REEL = {"title": "टीवी", "hook": "Remember Sunday mornings?", "voiceover": "v", "scenes": [{"seconds": 6, "visual": "tv", "voiceover": "In 1997 it began", "on_screen_text": "SUNDAY"}] * 7, "caption": "It ran for 555 episodes",
        "hashtags": ["#a b"], "claims": ["It was watched by martians"]}


def test_content_retries_bad_shapes_and_lists_claims_to_check(brain):
    tid = add()
    verified(tid)
    n = []
    def reply(s, u):
        n.append(u)
        if '"facebook_post"' in u:
            return {"facebook_post": {"text": "Sundays."}}
        return {"reel": {**REEL, "scenes": REEL["scenes"][:2]}} if len(n) == 1 else {"reel": REEL}
    brain.reply = reply
    ids = content.generate(tid, ["reel", "facebook_post"], "hi", "funny", "asha")
    assert len(ids) == 2 and "add up to 12 seconds" in n[1]
    with session_scope() as s:
        r = s.get(ContentItem, ids[0])
        assert r.language == "hi" and r.created_by == "asha" and any("555" in w for w in r.warnings) and any("martians" in w for w in r.warnings) and not any("1997" in w for w in r.warnings)


def test_facts_must_be_quoted_from_the_article(web, brain):
    tid = add()
    good = {"title": "Premiere", "headline": "SUNDAY HERO", "claim": "Shaktimaan premiered on DD National in 1997.", "year": 1997, "scope": "national", "quote": "The series premiered on DD National in September 1997 and became very popular with children."}
    brain.reply = lambda s, u: {"facts": [good, {**good, "title": "Invented", "quote": "It won an Academy Award in 1999 in Los Angeles."}, {**good, "title": "Wrong number", "claim": "It ran 900 episodes from 1997."}]}
    made = facts.suggest(tid)
    assert len(made) == 1
    with session_scope() as s:
        f = s.get(Fact, made[0])
        assert f.status == "source_checked" and f.sources[0]["url"] == "https://en.wikipedia.org/wiki/Shaktimaan" and f.tags == [f"trend:{tid}"]


# ------------------------------------------------------------------ trend to reel
def test_reel_needs_verified_facts(client, monkeypatch):
    tid = add()
    ids = verified(tid)
    monkeypatch.setattr("app.trends.router.enqueue", lambda *a, **k: 1)
    with session_scope() as s:
        s.get(Fact, ids[0]).status = "source_checked"
    r = client.post(f"/api/trends/topics/{tid}/reel", json={"fact_ids": ids})
    assert r.status_code == 409 and "verified" in r.json()["detail"]
    assert client.post(f"/api/trends/topics/{tid}/reel", json={"fact_ids": ids[1:]}).status_code == 409
    verified(tid)
    assert client.post(f"/api/trends/topics/{tid}/reel", json={"fact_ids": ids, "language": "mr"}).status_code == 409  # no AI: English only
    rid = client.post(f"/api/trends/topics/{tid}/reel", json={"fact_ids": ids}).json()["reel_id"]
    with session_scope() as s:
        reel = s.get(Reel, rid)
        ep = s.get(Episode, reel.episode_id)
        assert reel.trend_topic_id == tid and reel.predicted_score == s.get(TrendingTopic, tid).score and s.get(Series, ep.series_id).code == "TR" and ep.fact_ids == ids
        from app.services.scriptwriter import write_script

        assert len([x for x in write_script(s, ep, rid)[0]["scenes"] if x["beat"] == "nostalgia"]) == 4


def test_automatic_mode_is_opt_in_capped_and_never_verifies(client, monkeypatch):
    started = []
    monkeypatch.setattr(reels, "enqueue", lambda *a, **k: started.append(k))
    tid = add()
    assert reels.automatic() is None  # approval mode
    assert client.put("/api/trends/settings", json={"automation": "automatic"}).status_code == 400
    assert client.put("/api/trends/settings", json={"automation": "automatic", "confirm_text": "I approve automatic reels", "min_score": 40}).json()["automation"] == "automatic"
    assert reels.automatic() is None  # no verified facts
    verified(tid)
    rid = reels.automatic()
    assert rid and started and reels.automatic() is None  # one a day
    with session_scope() as s:
        assert s.get(Reel, rid).status == "draft"


def test_hindi_reel_uses_hindi_text_font_and_fails_clearly_without_ai(brain):
    from app.services import scriptwriter, storyboard
    from app.services.render import font, headline_layer, subtitle_layer

    tid = add()
    ids = verified(tid)
    seen = {}
    def reply(system, user):
        seen["system"] = system
        line = "रविवार की सुबह हम सब एक साथ टीवी के सामने बैठ जाते थे और इंतज़ार करते थे"
        return {"title": "रविवार", "target_year": 1997, "caption": "यादें", "hashtags": ["#x"], "scenes": [
            {"beat": "hook", "narration": "याद है रविवार की सुबह?", "on_screen_text": "याद है?", "fact_ids": []}, {"beat": "time_transition", "narration": "चलो 1997 में", "on_screen_text": "1997", "fact_ids": []},
            *[{"beat": "nostalgia", "narration": line, "on_screen_text": "रविवार", "kicker": "1997", "fact_ids": [i]} for i in ids],
            {"beat": "emotional", "narration": line, "on_screen_text": "", "fact_ids": []}, {"beat": "engagement", "narration": "आपको क्या याद है?", "on_screen_text": "बताइए", "fact_ids": []},
            {"beat": "end_card", "narration": "", "on_screen_text": "PART 02", "fact_ids": []}]}
    brain.reply = reply
    with session_scope() as s:
        r = reels.create(s, s.get(TrendingTopic, tid), ids, "hi", "t")
        ep = s.get(Episode, r.episode_id)
        script, _, w = scriptwriter.write_script(s, ep, r.id)
        assert not w and "Hindi" in seen["system"] and storyboard.build(script, "TR", 1, ep.language)["language"] == "hi"
        brain.reply = lambda *a: (_ for _ in ()).throw(ValueError("bad"))
        with pytest.raises(scriptwriter.ScriptValidationError, match="English only"):
            scriptwriter.write_script(s, ep, r.id)
    assert "Mukta" in font("display", 50, "रविवार").path and "Anton" in font("display", 50, "SUNDAY").path
    assert headline_layer("रविवार की सुबह", "१९९७")[:, :, 3].any() and subtitle_layer("याद है रविवार?")[:, :, 3].any()
    assert scriptwriter._numbers("१९९७ और 5") == {"1997", "5"}


def test_marathi_voice_uses_a_model_that_speaks_marathi(monkeypatch):
    from app.services.providers import tts

    s, sent = get_settings(), []
    for k, v in {"tts_provider": "elevenlabs", "elevenlabs_api_key": "k", "elevenlabs_voice_id": "v"}.items():
        monkeypatch.setattr(s, k, v)
    http = httpx.Client(transport=httpx.MockTransport(lambda r: (sent.append(r.read().decode()), httpx.Response(200, content=b"x"))[1]))
    tts.synthesize("आठवणी", http, "mr"), tts.synthesize("यादें", http, "hi")
    assert "eleven_v3" in sent[0] and "eleven_multilingual_v2" in sent[1]


def test_pictures_for_carousels(monkeypatch):
    import cv2

    monkeypatch.setattr(get_settings(), "image_provider", "procedural")
    tid = add()
    with session_scope() as s:
        i = ContentItem(topic_id=tid, format="carousel", body={"slides": [{"heading": "रविवार की सुबह की यादें", "text": "एक टीवी, पूरा मोहल्ला", "visual": "tv"}, {"heading": "One TV, whole colony", "text": "Who had one?"}]})
        s.add(i)
        s.flush()
        iid = i.id
    assert len(cards.build(iid)) == 2
    assert cv2.imread(str(storage.local_path(f"trends/{iid}/carousel_01.jpg"))).shape == (1350, 1080, 3)


# ------------------------------------------------------------------ schedules
def test_schedules_run_one_at_a_time_and_only_when_due(monkeypatch):
    from app import jobs

    monkeypatch.setattr(jobs, "dispatch", lambda j: None)
    assert schedules.run_due() is None  # just created: nothing due yet
    later = now() + timedelta(minutes=40)
    assert schedules.run_due(later) == "signals" and schedules.run_due(later) is None  # still queued
    with session_scope() as s:
        s.scalar(select(Job).where(Job.kind == "trends_research")).status = "done"
    assert schedules.run_due(later) == "rankings"
    with session_scope() as s:
        for j in s.scalars(select(Job).where(Job.kind == "trends_research")).all():
            j.status = "done"
        for r in s.scalars(select(ResearchSchedule)).all():
            r.enabled = False
    assert schedules.run_due(later + timedelta(days=30)) is None


def test_tick_survives_a_trend_failure(monkeypatch):
    from app.services import scheduler

    monkeypatch.setattr("app.trends.schedules.run_due", lambda at: 1 / 0)
    out = scheduler.tick()
    assert "claimed" in out and "division" in out["trends_error"]


def test_every_schedule_runs(web, inline, client):
    make_account()
    client.get("/api/trends/settings")
    for key in schedules.DEFAULTS:
        with session_scope() as s:
            s.execute(delete(Job).where(Job.kind == "trends_research"))
        j = client.get(f"/api/trends/jobs/{client.post(f'/api/trends/schedules/{key}/run').json()['job_id']}").json()
        assert j["status"] == "done", j
    d = client.get("/api/trends/dashboard").json()
    assert d["kpis"]["topics"] > 40 and d["kpis"]["ideas"] == 8 and d["daily"]["top"] and d["daily"]["next"].startswith("Publish next")
    assert client.get("/api/trends/analytics").json()["last_weekly"]
    assert client.get("/api/trends/history").json()["items"][0]["title"] == "Shaktimaan"


# ------------------------------------------------------------------ learning
def test_learning_waits_for_data_then_nudges_and_compares(client):
    with session_scope() as s:
        s.execute(delete(MediaInsight))  # left by other tests
    acct = make_account()
    tv, cr = add("Doordarshan"), add("1983 cricket world cup")
    made = []
    with session_scope() as s:
        assert learning.adjustments(s) == {} and learning.publishing_window(s)["basis"] == "default"
    base = datetime(2026, 12, 7, 14, 0, tzinfo=timezone.utc)  # Monday 19:30 IST
    for i in range(8):
        rid = make_rendered_reel()
        aid = approve(rid)
        with session_scope() as s:
            r = s.get(Reel, rid)
            r.trend_topic_id, r.predicted_score, r.duration_s = (tv if i < 4 else cr), 80 - i, 40
            pj = PublishJob(reel_id=rid, account_id=acct, approval_id=aid, scheduled_at=base, status="published", published_at=base + timedelta(days=i % 2))
            s.add(pj)
            s.flush()
            s.add(MediaInsight(publish_job_id=pj.id, metrics={"reach": 1000, "likes": 90 if i < 4 else 10, "shares": 8 - i, "ig_reels_avg_watch_time": 20000}))
            made.append((rid, pj.id))
    try:
        d = client.get("/api/trends/analytics").json()
        assert d["ready"] and d["adjustments"]["Old television serials"]["points"] == 10 and d["adjustments"]["Cricket nostalgia"]["points"] == -10
        assert d["window"]["basis"] == "measured" and d["prediction"]["rank_correlation"] == 1.0 and d["best_watched"][0]["watched_pct"] == 50
        with session_scope() as s:
            t = s.get(TrendingTopic, tv)
            collect.rescore(s, t)
            assert t.rank_score == min(100, t.score + 10)  # shown separately from the score itself
    finally:
        with session_scope() as s:
            for rid, pj in made:
                s.execute(delete(PublishJob).where(PublishJob.id == pj))
                s.execute(delete(Reel).where(Reel.id == rid))


# ------------------------------------------------------------------ API
def test_api_paging_filters_validation_and_audit(client, web, inline):
    collect.run_sources(["google_trends", "wikipedia", "onthisday"])
    collect.rescore_all()
    p = client.get("/api/trends/topics", params={"page_size": 5}).json()
    assert len(p["items"]) == 5 and p["total"] > 40 and p["items"][0]["rank_score"] >= p["items"][4]["rank_score"]
    assert not any("accident" in t["title"] for t in client.get("/api/trends/topics", params={"view": "search"}).json()["items"])
    assert any("accident" in t["title"] for t in client.get("/api/trends/topics", params={"view": "search", "include_sensitive": True}).json()["items"])
    for v in ("nostalgia", "india", "maharashtra", "mumbai", "regional", "videos", "anniversaries", "instagram", "all"):
        assert client.get("/api/trends/topics", params={"view": v}).status_code == 200
    assert client.get("/api/trends/topics", params={"view": "maharashtra"}).json()["items"][0]["title"] == "ganesh chaturthi 1990s memories"
    assert client.get("/api/trends/topics", params={"q": "%"}).status_code == 200
    assert client.get("/api/trends/topics", params={"page": 0}).status_code == 422
    t = p["items"][0]
    full = client.get(f"/api/trends/topics/{t['id']}").json()
    for k in ("title", "category_label", "sources", "first_seen", "indicators", "growth", "audience", "hashtags", "competition", "score", "why", "angle", "window"):  # the 13 required details
        assert k in full
    assert client.post(f"/api/trends/topics/{t['id']}/score").json()["total"] == full["score"]
    assert client.post(f"/api/trends/topics/{t['id']}/generate", json={"formats": ["reel"]}).status_code == 409  # no AI key
    assert client.post(f"/api/trends/topics/{t['id']}/generate", json={"formats": ["poem"]}).status_code == 400
    assert client.patch(f"/api/trends/topics/{t['id']}", json={"status": "dismissed"}).json()["status"] == "dismissed"
    assert client.get("/api/trends/topics/999999").status_code == 404 and client.post("/api/trends/discover", json={"sources": ["tiktok"]}).status_code == 400
    assert client.patch("/api/trends/schedules/signals", json={"interval_minutes": 31}).status_code == 200 and client.patch("/api/trends/schedules/daily", json={"interval_minutes": 60}).status_code == 400
    assert client.get("/api/trends/logs", params={"kind": "audit"}).json()["total"] >= 2
    assert client.post("/api/trends/sources/google_trends/test").json() == {"ok": True, "message": "2 trending searches read"}
    assert client.post("/api/trends/sources/x/test").json()["ok"] is False
    assert client.get("/openapi.json").json()["paths"]["/api/trends/topics"]


def test_draft_must_be_checked_before_approval(client):
    tid = add()
    with session_scope() as s:
        i = ContentItem(topic_id=tid, format="facebook_post", body={"text": "It ended in 2005.", "claims": []}, warnings=["x"])
        s.add(i)
        s.flush()
        iid = i.id
    assert client.patch(f"/api/trends/content/{iid}", json={"body": {"text": ""}}).status_code == 422
    assert "2005" in client.patch(f"/api/trends/content/{iid}", json={"body": {"text": "It ended in 2005."}}).json()["warnings"][0]
    assert client.patch(f"/api/trends/content/{iid}", json={"status": "approved"}).status_code == 409
    assert client.patch(f"/api/trends/content/{iid}", json={"status": "approved", "checked": True}).json()["approved_by"] == "studio"
    assert client.patch(f"/api/trends/content/{iid}", json={"body": {"text": "Who remembers?"}}).json()["status"] == "draft"


def test_read_only_and_standard_users(client, monkeypatch):
    from app import security
    from app.platform_auth import PlatformIdentity

    level = {"v": "standard"}
    monkeypatch.setattr(get_settings(), "platform_app", "timemachine")
    monkeypatch.setattr(security, "platform_verifier", lambda: type("V", (), {"verify": lambda self, t, app: PlatformIdentity("1", "asha", "Asha", "", level["v"], "standard")})())
    h = {"x-platform-assertion": "t"}
    assert client.post("/api/trends/topics", json={"title": "Doordarshan"}, headers=h).status_code == 200
    assert client.put("/api/trends/settings", json={"min_score": 70}, headers=h).status_code == 403
    level["v"] = "read_only"
    assert client.post("/api/trends/topics", json={"title": "Doordarshan"}, headers=h).status_code == 403 and client.get("/api/trends/dashboard", headers=h).status_code == 200
    level["v"] = "manager"
    assert client.put("/api/trends/settings", json={"min_score": 70}, headers=h).json()["min_score"] == 70


def test_source_links_cannot_reach_the_internal_network():
    from app.services.research import check_sources, public_url

    assert not public_url("http://127.0.0.1/") and not public_url("http://169.254.169.254/latest") and not public_url("file:///etc/passwd") and not public_url("http://1.1.1.1:6379/")
    r = check_sources(Fact(title="x", headline="", claim="In 1999", sources=[{"url": "http://127.0.0.1/admin"}]))
    assert not r["ok"] and r["results"][0]["error"] == "UnsupportedProtocol"


# ------------------------------------------------------------------ migration
def test_migration_adds_columns_to_an_existing_database(tmp_path):
    from sqlalchemy import create_engine

    from app import migrations

    e = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with e.begin() as c:
        c.execute(text("CREATE TABLE instagram_accounts (id INTEGER PRIMARY KEY, active BOOLEAN)"))
        c.execute(text("CREATE TABLE oauth_states (state VARCHAR PRIMARY KEY)"))
        c.execute(text("CREATE TABLE episodes (id INTEGER PRIMARY KEY, title VARCHAR)"))
        c.execute(text("CREATE TABLE reels (id INTEGER PRIMARY KEY, title VARCHAR)"))
        c.execute(text("INSERT INTO episodes VALUES (1, 'Old')"))
    assert migrations.run(e) == [1, 2, 3, 4, 5, 6] and migrations.run(e) == []
    with e.begin() as c:
        assert c.execute(text("SELECT title, language FROM episodes")).one() == ("Old", "en")
        assert {"trend_topic_id", "predicted_score"} <= {x["name"] for x in inspect(c).get_columns("reels")}
