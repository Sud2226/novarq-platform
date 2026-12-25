from __future__ import annotations

from sqlalchemy import select

from ..db import session_scope
from . import collect, competitors, ideas, learning, taxonomy
from .models import ContentIdea, ResearchLog, TrendingTopic, TrendReport
from .util import now, units_today, utc


def daily() -> int:
    with session_scope() as db:
        top = db.scalars(collect.active_topics(db, 2).where(TrendingTopic.kind != "video", TrendingTopic.sensitive_reason == "").order_by(TrendingTopic.rank_score.desc()).limit(10)).all()
        rows = [{"id": t.id, "title": t.title, "category": taxonomy.label(t.category), "score": t.score, "growth": ideas.trajectory(db, t)["text"], "why": (t.enrichment or {}).get("why", ""),
                 "angle": (t.enrichment or {}).get("angle") or ideas.rule_idea(db, t)["angle"]} for t in top]
        errs = {}
        for r in db.scalars(select(ResearchLog).where(ResearchLog.action == "fetch").order_by(ResearchLog.id.desc()).limit(60)).all():
            errs.setdefault(r.source, r.message if r.status == "error" else "")
        first = rows[0] if rows else None
        db.add(rep := TrendReport(kind="daily", body={"top": rows, "new_ideas": db.query(ContentIdea).filter(ContentIdea.status == "new").count(), "window": learning.publishing_window(db),
                                                       "source_problems": {k: v for k, v in errs.items() if v}, "ai_calls": units_today(db, "ai"),
                                                       "next": f"Publish next: {first['title']}. {first['angle']}" if first else "No topics yet. Check the sources in Research Settings."}))
        db.flush()
        return rep.id


def weekly() -> int:
    with session_scope() as db:
        db.add(rep := TrendReport(kind="weekly", body={"learning": learning.summary(db), "gaps": competitors.gaps(db)}))
        db.flush()
        return rep.id


def out(r: TrendReport | None) -> dict | None:
    return {"id": r.id, "kind": r.kind, "created_at": utc(r.created_at).isoformat(), **r.body} if r else None


__all__ = ["daily", "weekly", "out", "now"]
