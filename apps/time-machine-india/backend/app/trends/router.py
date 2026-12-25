"""REST API for AI Trend Intelligence. Same sign-in as the rest of the studio; settings need a manager."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..jobs import enqueue
from ..models import Asset, Fact, Job, Reel
from ..serializers import fact as ser_fact
from ..storage import studio_url
from . import ai, cards, collect, competitors, content, ideas, learning, reels, reports, schedules, scoring, taxonomy
from .models import (AuditLog, CompetitorProfile, ContentIdea, ContentItem, ResearchLog, TrackedHashtag, TrendingTopic, TrendMetric, TrendReport, TrendScore, TrendSource, WatchTerm)
from .sources import Signal, SourceError, news, registry
from .util import audit, http_client, now, settings_row, units_today, utc

router = APIRouter(prefix="/api/trends", tags=["AI Trend Intelligence"])
CONFIRM = "I approve automatic reels"
Language = Literal["en", "hi", "mr"]


def actor(request: Request) -> str:
    u = getattr(request.state, "platform_user", None)
    return u.username if u else "studio"


def manager(request: Request) -> str:
    u = getattr(request.state, "platform_user", None)
    if u and not u.at_least("manager"):
        raise HTTPException(403, "Changing research settings needs manager access")
    return actor(request)


def iso(dt):
    return utc(dt).isoformat() if dt else None


def need(row, what: str):
    if row is None:
        raise HTTPException(404, f"{what} not found")
    return row


def page_of(db: Session, stmt, page: int, size: int, ser) -> dict:
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    return {"items": [ser(x) for x in db.scalars(stmt.limit(size).offset((page - 1) * size)).all()], "total": total, "page": page, "page_size": size}


# ------------------------------------------------------------------ output shapes
def ser_topic(db: Session, t: TrendingTopic, full: bool = False) -> dict:
    s = db.scalar(select(TrendScore).where(TrendScore.topic_id == t.id).order_by(TrendScore.id.desc()).limit(1))
    e = t.enrichment or {}
    out = {"id": t.id, "title": t.title, "kind": t.kind, "category": t.category, "category_label": taxonomy.label(t.category), "nostalgia": t.nostalgia, "era": t.era, "geos": t.geos,
           "platforms": t.platforms, "sensitive_reason": t.sensitive_reason, "status": t.status, "score": t.score, "rank_score": t.rank_score, "band": scoring.band(t.score),
           "adjustment": s.adjustment if s else 0, "measured_share": s.measured_share if s else 0, "growth": ideas.trajectory(db, t), "first_seen": iso(t.first_seen), "last_seen": iso(t.last_seen),
           "indicators": [p["note"] for p in (s.parts if s else []) if p["basis"] == "measured" and p["key"] in ("engagement", "search")][:1]}
    if t.kind == "video":
        out["video"] = _video(db, t)
    if not full:
        return out
    comp = next((p for p in (s.parts if s else []) if p["key"] == "competition"), None)
    out.update(
        parts=s.parts if s else [], score_version=s.version if s else None, scored_at=iso(s.computed_at) if s else None, estimates=e,
        why=e.get("why") or "", angle=e.get("angle") or ideas.rule_idea(db, t)["angle"], angle_basis="ai_estimate" if e.get("angle") else "rule", audience=e.get("audience") or "",
        hashtags=ideas.rule_idea(db, t)["hashtags"], window=learning.publishing_window(db),
        competition={"level": "Not checked yet"} if comp is None or comp["basis"] != "measured" else {"level": "Low" if comp["value"] >= 65 else "Medium" if comp["value"] >= 35 else "High", "note": comp["note"]},
        sources=[{"source": x.source, "url": x.url, "title": x.title, "publisher": x.publisher, "geo": x.geo, "last_seen": iso(x.last_seen)}
                 for x in db.scalars(select(TrendSource).where(TrendSource.topic_id == t.id).order_by(TrendSource.last_seen.desc()).limit(20)).all()],
        metrics=[{"source": m.source, "metric": m.metric, "geo": m.geo, "value": m.value, "at": iso(m.observed_at)}
                 for m in db.scalars(select(TrendMetric).where(TrendMetric.topic_id == t.id).order_by(TrendMetric.observed_at.desc()).limit(200)).all()][::-1],
        scores=[{"total": x.total, "at": iso(x.computed_at)} for x in db.scalars(select(TrendScore).where(TrendScore.topic_id == t.id).order_by(TrendScore.id.desc()).limit(60)).all()][::-1],
        facts=[ser_fact(f) for f in _facts(db, t)],
        ideas=[ser_idea(db, i) for i in db.scalars(select(ContentIdea).where(ContentIdea.topic_id == t.id).order_by(ContentIdea.id.desc()).limit(5)).all()],
        content=[ser_item(db, i) for i in db.scalars(select(ContentItem).where(ContentItem.topic_id == t.id, ContentItem.status != "archived").order_by(ContentItem.id.desc()).limit(40)).all()],
        reels=[{"id": r.id, "title": r.title, "status": r.status} for r in db.scalars(select(Reel).where(Reel.trend_topic_id == t.id).order_by(Reel.id.desc())).all()])
    return out


def _video(db: Session, t: TrendingTopic) -> dict:
    src = db.scalar(select(TrendSource).where(TrendSource.topic_id == t.id, TrendSource.source == "youtube").order_by(TrendSource.last_seen.desc()).limit(1))
    if src is None:
        return {}
    stats = {}
    for m in db.scalars(select(TrendMetric).where(TrendMetric.topic_id == t.id, TrendMetric.source == "youtube").order_by(TrendMetric.observed_at)).all():
        stats[m.metric] = m.value
    return {"url": src.url, "channel": src.publisher, "published_at": src.data.get("published_at"), "short": src.data.get("short"), "query": src.data.get("query"), "tags": src.data.get("tags", []), **stats}


def _facts(db: Session, t: TrendingTopic) -> list[Fact]:
    tag, seen = f"trend:{t.id}", {f.id: f for f in content.topic_facts(db, t, 20)}
    for f in db.scalars(select(Fact).where(Fact.status.in_(["candidate", "source_checked"]))).all():
        if tag in (f.tags or []):
            seen[f.id] = f
    return sorted(seen.values(), key=lambda f: (f.year, f.id))


def ser_idea(db: Session, i: ContentIdea) -> dict:
    t = db.get(TrendingTopic, i.topic_id)
    relevance = next((p for p in (db.scalar(select(TrendScore.parts).where(TrendScore.topic_id == t.id).order_by(TrendScore.id.desc()).limit(1)) or []) if p["key"] == "relevance"), None)
    return {"id": i.id, "topic": {"id": t.id, "title": t.title, "score": t.score, "band": scoring.band(t.score), "category_label": taxonomy.label(t.category)}, "title": i.title, "angle": i.angle, "hook": i.hook,
            "caption": i.caption, "outline": i.outline, "hashtags": i.hashtags, "window": i.window, "language": i.language, "engine": i.engine, "status": i.status, "relevance": relevance, "created_at": iso(i.created_at)}


def ser_item(db: Session, i: ContentItem) -> dict:
    files = [db.get(Asset, a) for a in i.asset_ids or []]
    return {"id": i.id, "topic_id": i.topic_id, "topic": db.get(TrendingTopic, i.topic_id).title, "format": i.format, "format_label": content.FORMATS[i.format]["label"], "language": i.language, "style": i.style,
            "body": i.body, "warnings": i.warnings, "engine": i.engine, "status": i.status, "created_by": i.created_by, "approved_by": i.approved_by, "created_at": iso(i.created_at), "updated_at": iso(i.updated_at),
            "pictures": [studio_url(a.key) for a in files if a], "can_make_pictures": i.format in cards.SIZES}


def ser_job(j: Job) -> dict:
    return {"id": j.id, "kind": j.kind, "status": j.status, "log": [x["msg"] for x in j.log[-20:]], "error": (j.error or "").split("\n")[0], "created_at": iso(j.created_at)}


# ------------------------------------------------------------------ discover
class DiscoverIn(BaseModel):
    sources: list[str] | None = None
    force: bool = False


@router.post("/discover")
def discover(body: DiscoverIn, request: Request, db: Session = Depends(get_db, scope="function")):
    """Start a research run now. Sources read recently are skipped unless `force` is set."""
    unknown = set(body.sources or []) - set(registry())
    if unknown:
        raise HTTPException(400, f"Unknown source: {', '.join(sorted(unknown))}")
    who = manager(request) if body.force else actor(request)
    running = db.scalar(select(Job).where(Job.kind == "trends_research", Job.status.in_(["queued", "running"])).order_by(Job.id.desc()).limit(1))
    if running:
        return {"job_id": running.id, "already_running": True}
    audit(db, who, "discover", ",".join(body.sources or ["all"]), force=body.force)
    db.commit()
    return {"job_id": enqueue("trends_research", schedule="signals", force=body.force, sources=body.sources)}


@router.get("/jobs/{job_id}")
def job(job_id: int, db: Session = Depends(get_db, scope="function")):
    j = need(db.get(Job, job_id), "Job")
    if not j.kind.startswith("trends_"):
        raise HTTPException(404, "Job not found")
    return ser_job(j)


@router.get("/topics")
def topics(view: Literal["top", "nostalgia", "india", "maharashtra", "mumbai", "regional", "search", "videos", "anniversaries", "instagram", "all"] = "top", category: str | None = None, q: str | None = None,
           days: int = Query(7, ge=1, le=180), sort: Literal["score", "new", "recent"] = "score", include_sensitive: bool = False, status: Literal["active", "dismissed"] = "active",
           page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100), db: Session = Depends(get_db, scope="function")):
    T = TrendingTopic
    stmt = select(T).where(T.status == status, T.last_seen >= now() - timedelta(days=days))
    seen_in = lambda *geos: T.id.in_(select(TrendSource.topic_id).where(TrendSource.geo.in_(geos)))  # noqa: E731
    stmt = stmt.where(T.kind == "video") if view == "videos" else stmt.where(T.kind != "video") if view != "all" else stmt
    if view == "top":
        stmt = stmt.where(T.category != "other")
    where = {"nostalgia": T.nostalgia.is_(True), "india": seen_in("IN"), "maharashtra": seen_in("IN-MH", "IN-MH-MUMBAI"), "mumbai": or_(seen_in("IN-MH-MUMBAI"), T.key.like("%mumbai%"), T.key.like("%bombay%"), T.key.like("%मुंबई%")),
             "regional": or_(seen_in("LANG-MR"), T.category.in_(["regional", "maharashtra", "festivals"])), "search": T.id.in_(select(TrendSource.topic_id).where(TrendSource.source == "google_trends")),
             "anniversaries": T.kind == "anniversary", "instagram": T.id.in_(select(TrendSource.topic_id).where(TrendSource.source == "instagram"))}.get(view)
    if where is not None:
        stmt = stmt.where(where)
    if category:
        stmt = stmt.where(T.category == category)
    if q:
        stmt = stmt.where(T.key.contains(taxonomy.normalise(q), autoescape=True))
    if not include_sensitive:
        stmt = stmt.where(T.sensitive_reason == "")
    order = {"score": (T.rank_score.desc(), T.id), "new": (T.first_seen.desc(), T.id), "recent": (T.last_seen.desc(), T.id)}[sort]
    return page_of(db, stmt.order_by(*order), page, page_size, lambda t: ser_topic(db, t))


class TopicIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)


@router.post("/topics")
def add_topic(body: TopicIn, request: Request, db: Session = Depends(get_db, scope="function")):
    """Add a subject by hand."""
    t = collect.upsert(db, Signal(title=body.title.strip(), source="manual", external_id=taxonomy.normalise(body.title), kind="manual", publisher=actor(request), evidence_title="Added by hand"))
    t.status = "active"
    collect.rescore(db, t)
    audit(db, actor(request), "topic_added", t.id, title=t.title)
    return ser_topic(db, t, True)


@router.get("/topics/{topic_id}")
def topic(topic_id: int, db: Session = Depends(get_db, scope="function")):
    return ser_topic(db, need(db.get(TrendingTopic, topic_id), "Topic"), True)


class TopicPatch(BaseModel):
    status: Literal["active", "dismissed"] | None = None
    category: str | None = None
    nostalgia: bool | None = None
    clear_sensitive: bool = False


@router.patch("/topics/{topic_id}")
def patch_topic(topic_id: int, body: TopicPatch, request: Request, db: Session = Depends(get_db, scope="function")):
    t = need(db.get(TrendingTopic, topic_id), "Topic")
    if body.category is not None:
        if body.category not in taxonomy.CATEGORIES:
            raise HTTPException(400, "Unknown category")
        t.category = body.category
    if body.status:
        t.status = body.status
    if body.nostalgia is not None:
        t.nostalgia = body.nostalgia
    if body.clear_sensitive:
        manager(request)
        t.sensitive_reason = ""
    collect.rescore(db, t)
    audit(db, actor(request), "topic_changed", t.id, **body.model_dump(exclude_unset=True))
    return ser_topic(db, t, True)


@router.post("/topics/{topic_id}/score")
def score_topic(topic_id: int, db: Session = Depends(get_db, scope="function")):
    """Recalculate from stored measurements. The same inputs always give the same score."""
    t = need(db.get(TrendingTopic, topic_id), "Topic")
    s = collect.rescore(db, t)
    return {"total": s.total, "band": scoring.band(s.total), "adjustment": s.adjustment, "measured_share": s.measured_share, "parts": s.parts, "inputs": s.inputs, "version": s.version}


@router.get("/scoring")
def scoring_method():
    return {"version": scoring.VERSION, "weights": [{"key": k, "label": scoring.LABELS[k], "weight": w} for k, w in scoring.WEIGHTS.items()], "bands": [{"from": a, "label": b} for a, b in scoring.BANDS],
            "note": "A guide to where to spend effort, not a prediction that a post will go viral. YouTube numbers are shown but never scored, as YouTube's policies require."}


# ------------------------------------------------------------------ dashboard
@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db, scope="function")):
    T, day = TrendingTopic, now() - timedelta(hours=24)
    base = select(func.count(T.id)).where(T.status == "active", T.kind != "video")
    recent = base.where(T.last_seen >= now() - timedelta(days=7))
    last = db.scalar(select(func.max(ResearchLog.at)).where(ResearchLog.action == "fetch", ResearchLog.status == "ok"))
    running = db.scalar(select(Job).where(Job.kind == "trends_research", Job.status.in_(["queued", "running"])).order_by(Job.id.desc()).limit(1))
    report = lambda k: reports.out(db.scalar(select(TrendReport).where(TrendReport.kind == k).order_by(TrendReport.id.desc()).limit(1)))  # noqa: E731
    return {"kpis": {"topics": db.scalar(recent), "new_today": db.scalar(base.where(T.first_seen >= day)), "high_potential": db.scalar(recent.where(T.score >= 75, T.sensitive_reason == "")),
                     "nostalgia": db.scalar(recent.where(T.nostalgia.is_(True))), "ideas": db.scalar(select(func.count(ContentIdea.id)).where(ContentIdea.status == "new")),
                     "drafts": db.scalar(select(func.count(ContentItem.id)).where(ContentItem.status == "draft"))},
            "last_research": iso(last), "running_job": running.id if running else None, "daily": report("daily"), "ai_ready": ai.available()}


# ------------------------------------------------------------------ ideas and content
@router.get("/ideas")
def list_ideas(status: Literal["new", "used", "dismissed"] = "new", page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100), db: Session = Depends(get_db, scope="function")):
    stmt = select(ContentIdea).join(TrendingTopic, TrendingTopic.id == ContentIdea.topic_id).where(ContentIdea.status == status, TrendingTopic.status == "active", TrendingTopic.sensitive_reason == "")
    return page_of(db, stmt.order_by(TrendingTopic.rank_score.desc(), ContentIdea.id.desc()), page, page_size, lambda i: ser_idea(db, i))


class StatusIn(BaseModel):
    status: Literal["new", "used", "dismissed"]


@router.patch("/ideas/{idea_id}")
def patch_idea(idea_id: int, body: StatusIn, request: Request, db: Session = Depends(get_db, scope="function")):
    i = need(db.get(ContentIdea, idea_id), "Idea")
    i.status = body.status
    audit(db, actor(request), "idea_" + body.status, idea_id)
    return ser_idea(db, i)


@router.get("/formats")
def formats():
    return {"formats": [{"key": k, "label": v["label"]} for k, v in content.FORMATS.items()], "languages": {"en": "English", "hi": "Hindi", "mr": "Marathi"}, "styles": content.STYLES, "ai_ready": ai.available()}


class GenerateIn(BaseModel):
    formats: list[str] = Field(min_length=1, max_length=8)
    language: Language = "en"
    style: str = "warm"


@router.post("/topics/{topic_id}/generate")
def generate(topic_id: int, body: GenerateIn, request: Request, db: Session = Depends(get_db, scope="function")):
    """Write drafts for a topic: one format or a complete package."""
    t = need(db.get(TrendingTopic, topic_id), "Topic")
    bad = [f for f in body.formats if f not in content.FORMATS]
    if bad or body.style not in content.STYLES:
        raise HTTPException(400, f"Unknown format or style: {', '.join(bad) or body.style}")
    if t.sensitive_reason:
        raise HTTPException(409, f"This topic is marked sensitive ({t.sensitive_reason}). A manager can clear the mark.")
    if not ai.available():
        raise HTTPException(409, "Writing content needs an AI provider key (xAI, Anthropic or OpenAI). See Settings.")
    audit(db, actor(request), "content_generated", topic_id, formats=body.formats, language=body.language)
    db.commit()
    return {"job_id": enqueue("trends_content", topic_id=topic_id, formats=list(dict.fromkeys(body.formats)), language=body.language, style=body.style, actor=actor(request))}


@router.get("/content")
def list_content(status: Literal["draft", "approved", "archived"] | None = None, format: str | None = None, topic_id: int | None = None, page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
                 db: Session = Depends(get_db, scope="function")):
    stmt = select(ContentItem).where(ContentItem.status == status if status else ContentItem.status != "archived")
    if format:
        stmt = stmt.where(ContentItem.format == format)
    if topic_id:
        stmt = stmt.where(ContentItem.topic_id == topic_id)
    return page_of(db, stmt.order_by(ContentItem.id.desc()), page, page_size, lambda i: ser_item(db, i))


class ItemPatch(BaseModel):
    body: dict | None = None
    status: Literal["draft", "approved", "archived"] | None = None
    checked: bool = False


@router.patch("/content/{item_id}")
def patch_content(item_id: int, body: ItemPatch, request: Request, db: Session = Depends(get_db, scope="function")):
    """Edit, approve or archive a draft. Editing an approved draft makes it a draft again."""
    i = need(db.get(ContentItem, item_id), "Draft")
    if body.body is not None:
        if len(str(body.body)) > 60_000:
            raise HTTPException(413, "This draft is too long")
        errs = [e for e in content.check_shape(i.format, body.body) if "seconds" not in e]
        if errs:
            raise HTTPException(422, {"errors": errs})
        i.body, i.warnings = body.body, content.review(body.body, content.topic_facts(db, db.get(TrendingTopic, i.topic_id)))
        i.status, i.approved_by = "draft", ""
    if body.status == "approved":
        if i.warnings and not body.checked:
            raise HTTPException(409, "Check the listed claims first, then confirm that you have checked them.")
        i.approved_by = actor(request)
    if body.status:
        i.status = body.status
        if body.status != "approved":
            i.approved_by = ""
    audit(db, actor(request), "content_" + (body.status or "edited"), item_id, warnings=len(i.warnings))
    db.flush()
    return ser_item(db, i)


@router.post("/content/{item_id}/pictures")
def pictures(item_id: int, request: Request, db: Session = Depends(get_db, scope="function")):
    i = need(db.get(ContentItem, item_id), "Draft")
    if i.format not in cards.SIZES:
        raise HTTPException(400, "Pictures can be made for carousels, single-image posts and stories")
    audit(db, actor(request), "pictures_made", item_id)
    db.commit()
    return {"job_id": enqueue("trends_pictures", item_id=item_id)}


# ------------------------------------------------------------------ facts and reels
@router.post("/topics/{topic_id}/facts")
def suggest_facts(topic_id: int, request: Request, db: Session = Depends(get_db, scope="function")):
    """Find facts in the topic's Wikipedia article. They still need a person to verify them."""
    need(db.get(TrendingTopic, topic_id), "Topic")
    if not ai.available():
        raise HTTPException(409, "Finding facts needs an AI provider key. You can also add them on the Research page.")
    audit(db, actor(request), "facts_suggested", topic_id)
    db.commit()
    return {"job_id": enqueue("trends_facts", topic_id=topic_id)}


class ReelIn(BaseModel):
    fact_ids: list[str] = Field(max_length=6)
    language: Language = "en"
    content_id: int | None = None


@router.post("/topics/{topic_id}/reel")
def make_reel(topic_id: int, body: ReelIn, request: Request, db: Session = Depends(get_db, scope="function")):
    """Produce a reel through the studio's pipeline. Approval and scheduling work as for every other reel."""
    t = need(db.get(TrendingTopic, topic_id), "Topic")
    item = need(db.get(ContentItem, body.content_id), "Draft") if body.content_id else None
    if item and (item.topic_id != topic_id or item.format != "reel"):
        raise HTTPException(400, "That draft isn't a reel for this topic")
    try:
        r = reels.create(db, t, body.fact_ids, body.language, actor(request), item)
    except reels.NotReady as e:
        raise HTTPException(409, str(e)) from e
    db.commit()
    return {"reel_id": r.id, "job_id": enqueue("generate_reel", reel_id=r.id, from_stage="script")}


# ------------------------------------------------------------------ instagram, competitors
@router.get("/instagram")
def instagram_view(db: Session = Depends(get_db, scope="function")):
    collect.ensure_defaults(db)
    tags = db.scalars(select(TrackedHashtag).order_by(TrackedHashtag.active.desc(), TrackedHashtag.tag)).all()
    related: dict[str, dict] = {}
    for t in tags:
        for tag, n in (t.stats or {}).get("related", []) if t.active else []:
            r = related.setdefault(tag, {"tag": tag, "posts": 0, "seen_with": []})
            r["posts"] += n
            r["seen_with"].append(t.tag)
    used = sum(1 for t in tags if t.last_queried_at and utc(t.last_queried_at) > now() - timedelta(days=7))
    return {"hashtags": [{"id": t.id, "tag": t.tag, "active": t.active, "stats": t.stats, "last_error": t.last_error, "last_queried_at": iso(t.last_queried_at)} for t in tags],
            "related": sorted(related.values(), key=lambda r: (-r["posts"], r["tag"]))[:20], "queried_7d": used, "limit_7d": 30, "source": source_state(db, "instagram"),
            "audio": "Instagram's API doesn't share trending audio. Check it in the Instagram app before you post."}


class TagIn(BaseModel):
    tag: str = Field(min_length=2, max_length=80)


@router.post("/hashtags")
def add_tag(body: TagIn, request: Request, db: Session = Depends(get_db, scope="function")):
    tag = body.tag.strip().lstrip("#").lower()
    if not re.fullmatch(r"[\w\u0900-\u097F]+", tag):
        raise HTTPException(400, "A hashtag has letters, numbers and underscores only")
    t = db.scalar(select(TrackedHashtag).where(TrackedHashtag.tag == tag))
    if t is None:
        t = TrackedHashtag(tag=tag)
        db.add(t)
    t.active = True
    audit(db, actor(request), "hashtag_added", tag)
    db.flush()
    return {"id": t.id, "tag": t.tag}


@router.delete("/hashtags/{tag_id}")
def drop_tag(tag_id: int, request: Request, db: Session = Depends(get_db, scope="function")):
    t = need(db.get(TrackedHashtag, tag_id), "Hashtag")
    t.active = False  # kept, because Meta's 7-day limit still counts it
    audit(db, actor(request), "hashtag_removed", t.tag)
    return {"ok": True}


@router.get("/competitors")
def list_competitors(db: Session = Depends(get_db, scope="function")):
    return {"items": [competitors.analyse(db, p) for p in db.scalars(select(CompetitorProfile).order_by(CompetitorProfile.username)).all()], "gaps": competitors.gaps(db), "source": source_state(db, "instagram"),
            "note": "Public business and creator accounts only, through Meta's API. Likes and comments are public; reach, saves and shares belong to the account owner and aren't available."}


class CompetitorIn(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    note: str = Field("", max_length=500)


@router.post("/competitors")
def add_competitor(body: CompetitorIn, request: Request, db: Session = Depends(get_db, scope="function")):
    m = re.fullmatch(r"(?:https?://(?:www\.)?instagram\.com/)?@?([A-Za-z0-9._]{1,30})/?(?:\?.*)?", body.username.strip())
    if not m:
        raise HTTPException(400, "Enter an Instagram username, such as @example")
    name = m.group(1).lower()
    if db.scalar(select(CompetitorProfile).where(CompetitorProfile.username == name)):
        raise HTTPException(409, f"@{name} is already on the list")
    if (db.scalar(select(func.count(CompetitorProfile.id))) or 0) >= 25:
        raise HTTPException(409, "You can follow up to 25 profiles")
    p = CompetitorProfile(username=name, note=body.note)
    db.add(p)
    db.flush()
    audit(db, actor(request), "competitor_added", name)
    pid = p.id
    db.commit()
    return {"id": pid, "username": name, "job_id": enqueue("trends_competitor", profile_id=pid)}


@router.post("/competitors/{pid}/refresh")
def refresh_competitor(pid: int, db: Session = Depends(get_db, scope="function")):
    p = need(db.get(CompetitorProfile, pid), "Profile")
    if p.last_checked_at and now() - utc(p.last_checked_at) < timedelta(minutes=30) and not p.last_error:
        raise HTTPException(429, "Checked less than 30 minutes ago")
    return {"job_id": enqueue("trends_competitor", profile_id=pid)}


@router.delete("/competitors/{pid}")
def drop_competitor(pid: int, request: Request, db: Session = Depends(get_db, scope="function")):
    p = need(db.get(CompetitorProfile, pid), "Profile")
    audit(db, manager(request), "competitor_removed", p.username)
    db.delete(p)
    return {"ok": True}


# ------------------------------------------------------------------ analytics
@router.get("/analytics")
def analytics(db: Session = Depends(get_db, scope="function")):
    weekly = db.scalar(select(TrendReport).where(TrendReport.kind == "weekly").order_by(TrendReport.id.desc()).limit(1))
    return {**learning.summary(db), "last_weekly": iso(weekly.created_at) if weekly else None}


@router.get("/history")
def history(days: int = Query(30, ge=2, le=180), db: Session = Depends(get_db, scope="function")):
    """Then and now for topics with at least two measurements. YouTube is left out: its policies don't allow growth figures."""
    since, series = now() - timedelta(days=days), {}
    for m in db.scalars(select(TrendMetric).where(TrendMetric.observed_at >= since, TrendMetric.source.notin_(["youtube", "news"])).order_by(TrendMetric.observed_at)).all():
        series.setdefault((m.topic_id, m.source, m.metric, m.geo), []).append(m)
    rows = []
    for (tid, source, metric, _), ms in series.items():
        t = db.get(TrendingTopic, tid)
        if len(ms) < 2 or t.status != "active" or t.sensitive_reason or utc(ms[-1].observed_at) - utc(ms[0].observed_at) < timedelta(hours=6):
            continue
        rows.append({"id": tid, "title": t.title, "category_label": taxonomy.label(t.category), "nostalgia": t.nostalgia, "source": source, "metric": metric, "before": ms[0].value, "before_at": iso(ms[0].observed_at),
                     "now": ms[-1].value, "now_at": iso(ms[-1].observed_at), "change_pct": round(100 * (ms[-1].value / ms[0].value - 1), 1) if ms[0].value else None, "score": t.score,
                     "points": [m.value for m in ms[-30:]]})
    rows.sort(key=lambda r: -(r["change_pct"] if r["change_pct"] is not None else -1e9))
    return {"items": rows[:60], "total": len(rows), "days": days}


# ------------------------------------------------------------------ settings
def source_state(db: Session, key: str) -> dict:
    mod = registry()[key]
    last = db.scalar(select(ResearchLog).where(ResearchLog.source == key, ResearchLog.action == "fetch").order_by(ResearchLog.id.desc()).limit(1))
    ok, i = collect.last_success(db, key), mod.INFO
    ready = mod.configured()
    state = "not_connected" if not ready else "error" if last and last.status == "error" else "working" if ok else "not_tested"
    return {"key": key, "name": i.name, "provides": i.provides, "needs": i.needs, "limits": i.limits, "configured": ready, "state": state, "every_minutes": i.every_minutes, "last_success": iso(ok),
            "last_message": last.message if last and last.status == "error" else "", "last_items": last.items if last else 0, "units_today": units_today(db, key)}


@router.get("/settings")
def read_settings(db: Session = Depends(get_db, scope="function")):
    collect.ensure_defaults(db)
    s, cfg = settings_row(db), get_settings()
    return {"automation": s.automation, "automation_confirmed_at": iso(s.automation_confirmed_at), "confirm_text": CONFIRM, "auto_reels_per_day": s.auto_reels_per_day, "min_score": s.min_score, "language": s.language,
            "schedules": [{"key": r.key, "label": r.label, "interval_minutes": r.interval_minutes, "minimum_minutes": schedules.DEFAULTS[r.key][2], "enabled": r.enabled, "last_run_at": iso(r.last_run_at),
                           "next_run_at": iso(r.next_run_at), "last_status": r.last_status, "last_message": r.last_message} for r in schedules.ensure(db)],
            "sources": [source_state(db, k) for k in registry()] + [_news_state(db)],
            "ai": {"ready": ai.available(), "engine": ideas.llm.engine_label(), "calls_today": units_today(db, "ai"), "limit": cfg.trends_ai_calls_per_day},
            "watch": [{"id": w.id, "term": w.term, "wiki_title": w.wiki_title, "project": w.project, "category_label": taxonomy.label(w.category), "era": w.era, "active": w.active, "last_error": w.last_error}
                      for w in db.scalars(select(WatchTerm).order_by(WatchTerm.term)).all()],
            "categories": {k: v[0] for k, v in taxonomy.CATEGORIES.items()}, "scoring": scoring_method()}


def _news_state(db: Session) -> dict:
    last = db.scalar(select(ResearchLog).where(ResearchLog.source == "news").order_by(ResearchLog.id.desc()).limit(1))
    ok = db.scalar(select(func.max(ResearchLog.at)).where(ResearchLog.source == "news", ResearchLog.status == "ok"))
    return {"key": "news", "name": news.INFO.name, "provides": news.INFO.provides, "needs": "", "limits": news.INFO.limits, "configured": True, "every_minutes": 0, "last_success": iso(ok),
            "state": "not_tested" if last is None else "error" if last.status == "error" else "working", "last_message": last.message if last and last.status == "error" else "", "last_items": last.items if last else 0,
            "units_today": units_today(db, "news")}


class SettingsIn(BaseModel):
    automation: Literal["approval", "automatic"] | None = None
    confirm_text: str = ""
    auto_reels_per_day: int | None = Field(None, ge=1, le=5)
    min_score: int | None = Field(None, ge=40, le=95)
    language: Language | None = None


@router.put("/settings")
def write_settings(body: SettingsIn, request: Request, db: Session = Depends(get_db, scope="function")):
    who, s = manager(request), settings_row(db)
    if body.automation == "automatic" and s.automation != "automatic":
        if body.confirm_text.strip() != CONFIRM:
            raise HTTPException(400, f"To turn on automatic reels, type exactly: {CONFIRM}")
        s.automation_confirmed_at = now()
    if body.automation == "approval":
        s.automation_confirmed_at = None
    for k in ("automation", "auto_reels_per_day", "min_score", "language"):
        if getattr(body, k) is not None:
            setattr(s, k, getattr(body, k))
    audit(db, who, "settings_changed", "trends", **body.model_dump(exclude_none=True, exclude={"confirm_text"}))
    db.flush()
    return read_settings(db)


class ScheduleIn(BaseModel):
    interval_minutes: int | None = Field(None, ge=30, le=43_200)
    enabled: bool | None = None


@router.patch("/schedules/{key}")
def patch_schedule(key: str, body: ScheduleIn, request: Request, db: Session = Depends(get_db, scope="function")):
    who = manager(request)
    row = need({r.key: r for r in schedules.ensure(db)}.get(key), "Schedule")
    if body.interval_minutes is not None:
        low = schedules.DEFAULTS[key][2]
        if body.interval_minutes < low:
            raise HTTPException(400, f"This can run at most every {low} minutes, to respect the sources' limits")
        row.interval_minutes = body.interval_minutes
        row.next_run_at = (utc(row.last_run_at) or now()) + timedelta(minutes=body.interval_minutes)
    if body.enabled is not None:
        row.enabled = body.enabled
    audit(db, who, "schedule_changed", key, **body.model_dump(exclude_none=True))
    return {"key": key, "interval_minutes": row.interval_minutes, "enabled": row.enabled, "next_run_at": iso(row.next_run_at)}


@router.post("/schedules/{key}/run")
def run_schedule(key: str, request: Request, db: Session = Depends(get_db, scope="function")):
    row = need({r.key: r for r in schedules.ensure(db)}.get(key), "Schedule")
    if schedules.busy(db):
        raise HTTPException(409, "Research is already running. Wait for it to finish.")
    row.last_run_at, row.last_status = datetime.now(timezone.utc), "running"
    audit(db, actor(request), "schedule_run", key)
    db.commit()
    return {"job_id": enqueue("trends_research", schedule=key)}


@router.post("/sources/{key}/test")
def test_source(key: str, request: Request, db: Session = Depends(get_db, scope="function")):
    """One small real request, so 'working' always means it was tried."""
    from .sources import google_trends, instagram, onthisday, reddit, wikipedia, x, youtube

    manager(request)
    try:
        with http_client() as http:
            if key == "google_trends":
                r = http.get("https://trends.google.com/trending/rss", params={"geo": "IN"})
                if r.status_code >= 400:
                    raise SourceError(f"Google answered HTTP {r.status_code}")
                msg = f"{len(google_trends.parse(r.text, 'IN', now()))} trending searches read"
            elif key == "wikipedia":
                msg = f"{len(wikipedia.daily_views(http, 'en.wikipedia', 'Doordarshan'))} days of page views read"
            elif key == "onthisday":
                msg = f"{len(onthisday.fetch(http)[0])} Indian anniversaries read"
            elif key == "youtube":
                if not youtube.configured():
                    raise SourceError("Add YOUTUBE_API_KEY first")
                msg = f"{len(youtube._get(http, 'videos', part='id', chart='mostPopular', regionCode='IN', maxResults=5).get('items', []))} popular videos read"
            elif key == "instagram":
                uid, api = instagram.client(db, http)
                try:
                    msg = f"Hashtag search works ({len(api._get('ig_hashtag_search', user_id=uid, q='nostalgia').get('data', []))} match)"
                except instagram.ig.IGError as e:
                    raise SourceError(instagram.explain(e)) from e
            elif key in ("x", "reddit"):
                msg = f"{len({'x': x, 'reddit': reddit}[key].fetch(http)[0])} items read"
            elif key == "news":
                msg = f"{news.coverage(http, 'Doordarshan')[0]} articles found"
            else:
                raise HTTPException(404, "Source not found")
        return {"ok": True, "message": msg}
    except SourceError as e:
        return {"ok": False, "message": str(e)}
    except (httpx.HTTPError, ValueError, KeyError) as e:
        return {"ok": False, "message": f"Couldn't read an answer ({type(e).__name__})"}


class WatchIn(BaseModel):
    term: str = Field(min_length=2, max_length=160)
    wiki_title: str = Field(min_length=1, max_length=200)
    project: Literal["en.wikipedia", "hi.wikipedia", "mr.wikipedia"] = "en.wikipedia"
    category: str = "memories_90s"
    era: str = Field("", max_length=20)


@router.post("/watch")
def add_watch(body: WatchIn, request: Request, db: Session = Depends(get_db, scope="function")):
    if body.category not in taxonomy.CATEGORIES:
        raise HTTPException(400, "Unknown category")
    if db.scalar(select(WatchTerm).where(WatchTerm.project == body.project, WatchTerm.wiki_title == body.wiki_title)):
        raise HTTPException(409, "This article is already watched")
    if (db.scalar(select(func.count(WatchTerm.id)).where(WatchTerm.active.is_(True))) or 0) >= 150:
        raise HTTPException(409, "You can watch up to 150 subjects")
    w = WatchTerm(**body.model_dump())
    db.add(w)
    db.flush()
    audit(db, actor(request), "watch_added", w.term)
    return {"id": w.id}


@router.delete("/watch/{wid}")
def drop_watch(wid: int, request: Request, db: Session = Depends(get_db, scope="function")):
    w = need(db.get(WatchTerm, wid), "Subject")
    audit(db, actor(request), "watch_removed", w.term)
    db.delete(w)
    return {"ok": True}


@router.get("/logs")
def logs(kind: Literal["research", "audit"] = "research", page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100), db: Session = Depends(get_db, scope="function")):
    if kind == "audit":
        return page_of(db, select(AuditLog).order_by(AuditLog.id.desc()), page, page_size, lambda a: {"id": a.id, "at": iso(a.at), "actor": a.actor, "action": a.action, "target": a.target, "detail": a.detail})
    return page_of(db, select(ResearchLog).order_by(ResearchLog.id.desc()), page, page_size,
                   lambda r: {"id": r.id, "at": iso(r.at), "source": r.source, "action": r.action, "status": r.status, "units": r.units, "items": r.items, "message": r.message, "ms": r.duration_ms})
