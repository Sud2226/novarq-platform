from __future__ import annotations

from ..db import session_scope
from ..jobs import handler, job_log
from . import ai, cards, collect, competitors, content, facts, ideas, reels, reports
from .models import ResearchSchedule


@handler("trends_research")
def research(job_id=None, reel_id=None, schedule: str = "signals", force: bool = False, sources: list[str] | None = None, **_) -> None:
    say = lambda m: job_log(job_id, m)  # noqa: E731
    status, message = "done", ""
    try:
        if schedule == "signals":
            res = collect.run_sources(sources, force, say=say)
            message = "; ".join(f"{k}: {v}" for k, v in res.items() if v != "fresh") or "All sources are up to date"
        if schedule == "rankings":
            collect.rescore_all()
            message = f"{collect.check_news(say=say)} topics checked for news coverage"
        if schedule in ("signals", "rankings", "ideas"):
            n = collect.rescore_all()
            message = f"{message}; {n} topics scored".lstrip("; ")
        if schedule == "ideas":
            try:
                ideas.enrich()
            except ai.AIUnavailable as e:
                say(f"AI estimates skipped: {e}")
            competitors.refresh(say=say)
            message = f"{ideas.opportunities(say=say)} new ideas"
            reels.automatic(say)
        if schedule == "daily":
            collect.purge()
            reports.daily()
            message = "Report ready"
        if schedule == "weekly":
            reports.weekly()
            message = "Review ready"
        say(message)
    except Exception as e:
        status, message = "failed", f"{type(e).__name__}: {e}"
        raise
    finally:
        with session_scope() as db:
            r = db.get(ResearchSchedule, schedule)
            if r:
                r.last_status, r.last_message = status, message[:1000]


@handler("trends_content")
def write_content(job_id=None, reel_id=None, topic_id: int = 0, formats: list[str] | None = None, language: str = "en", style: str = "warm", actor: str = "", **_) -> None:
    ids = content.generate(topic_id, formats or ["reel"], language, style, actor, say=lambda m: job_log(job_id, m))
    job_log(job_id, f"{len(ids)} draft(s) saved")


@handler("trends_facts")
def find_facts(job_id=None, reel_id=None, topic_id: int = 0, **_) -> None:
    made = facts.suggest(topic_id, say=lambda m: job_log(job_id, m))
    job_log(job_id, f"{len(made)} fact(s) to check")


@handler("trends_pictures")
def make_pictures(job_id=None, reel_id=None, item_id: int = 0, **_) -> None:
    cards.build(item_id, say=lambda m: job_log(job_id, m))


@handler("trends_competitor")
def one_competitor(job_id=None, reel_id=None, profile_id: int = 0, **_) -> None:
    competitors.refresh(only=profile_id, say=lambda m: job_log(job_id, m))
