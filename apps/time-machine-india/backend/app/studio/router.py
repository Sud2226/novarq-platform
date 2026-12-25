"""REST API for the universal studio. Same sign-in and access levels as the rest of the app."""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

import cv2
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .. import storage
from ..config import get_settings, provider_status
from ..db import get_db
from ..jobs import enqueue
from ..models import Asset, Job, Reel
from ..services.providers import images, llm, tts, xai_video
from ..trends.router import actor, iso, manager, need, page_of
from ..trends.sources import SourceError
from ..trends.util import audit
from . import ai, archive, catalog, files, render, research, service, usage
from .models import AIUsage, BrandProfile, CreativePreference, StudioMedia, StudioProject, StudioScene, StudioVersion

router = APIRouter(prefix="/api/studio", tags=["Universal studio"])
public = APIRouter(prefix="/api/studio", tags=["Universal studio"])
SAMPLES = Path(__file__).parent / "samples"
Format = Literal["reel", "image", "carousel", "story", "package"]


def problem(e: Exception) -> HTTPException:
    return HTTPException(409, str(e))


# ------------------------------------------------------------------ output
def ser_media(m: StudioMedia | None) -> dict | None:
    if m is None:
        return None
    meta = {k: v for k, v in (m.meta or {}).items() if k in ("role", "license", "author", "page", "title", "checks", "clips", "stills", "credits", "voice", "slides", "options", "share_alike")}
    return {"id": m.id, "kind": m.kind, "origin": m.origin, "name": m.name, "url": files.link(m.id), "download_url": files.link(m.id, True), "mime": m.mime, "width": m.width, "height": m.height, "duration": m.duration, "size": m.size,
            "provider": m.provider, "prompt": m.prompt, "parent_id": m.parent_id, "project_id": m.project_id, "scene_id": m.scene_id, "meta": meta, "created_at": iso(m.created_at)}


def ser_scene(db: Session, s: StudioScene) -> dict:
    img, clip, voice = (db.get(StudioMedia, i) if i else None for i in (s.image_id, s.clip_id, s.voice_id))
    return {"id": s.id, "position": s.position, **service.scene_dict(s), "warnings": s.warnings, "error": s.error, "image": ser_media(img), "clip": ser_media(clip), "voice": ser_media(voice),
            "motion": "AI video clip" if clip and clip.origin == "generated" else "Your video" if clip else "Camera move on a still picture" if img else "Nothing yet",
            "voice_is_old": bool(voice and voice.origin == "generated" and voice.prompt != service.say_as(s.narration, _audio(db.get(StudioProject, s.project_id))["pronunciation"]))}


def _audio(p: StudioProject) -> dict:
    return {**service.DEFAULT_AUDIO, **(p.audio or {})}


def ser_job(j: Job | None) -> dict | None:
    return None if j is None else {"id": j.id, "kind": j.kind, "status": j.status, "message": j.log[-1]["msg"] if j.log else "", "error": re.sub(r"^\w+: ", "", (j.error or "").split("\n")[0]), "created_at": iso(j.created_at)}


def next_step(p: StudioProject, scenes: int) -> str:
    if p.format == "image":
        return "image" if p.brief_status == "approved" else "brief"
    if p.brief_status != "approved":
        return "brief"
    if p.format == "package":
        return "package"
    if p.brief.get("needs_research") and p.research_status not in ("approved", "skipped"):
        return "research"
    return "story" if not scenes else "preview" if p.render_id else "storyboard"


def ser_project(db: Session, p: StudioProject, full: bool = False) -> dict:
    rows = service.scenes_of(db, p.id)
    first = next((s.image_id for s in rows if s.image_id), None) or (db.scalar(select(StudioMedia.id).where(StudioMedia.project_id == p.id, StudioMedia.kind == "image", StudioMedia.origin != "uploaded").order_by(StudioMedia.id.desc()).limit(1)))
    out = {"id": p.id, "title": p.title, "topic": p.topic, "format": p.format, "format_label": catalog.FORMATS[p.format]["label"], "idea": p.idea, "brief_status": p.brief_status, "research_status": p.research_status, "step": next_step(p, len(rows)),
           "scene_count": len(rows), "finished": bool(p.render_id), "thumb": files.link(first), "parent_id": p.parent_id, "sample": p.sample, "created_by": p.created_by, "created_at": iso(p.created_at), "updated_at": iso(p.updated_at)}
    if not full:
        return out
    spans = render.timeline([{"duration": s.duration, "voice_seconds": (db.get(StudioMedia, s.voice_id).duration if s.voice_id and not _audio(p)["narration_id"] else None)} for s in rows])
    music, own = db.get(Asset, _audio(p)["music_id"]) if _audio(p)["music_id"] else None, db.get(StudioMedia, _audio(p)["narration_id"]) if _audio(p)["narration_id"] else None
    reel = db.get(Reel, p.reel_id) if p.reel_id else None
    out.update(config=p.config, brief=p.brief, research=p.research, story=p.story, audio=_audio(p), brand_id=p.brand_id, job=ser_job(db.get(Job, p.job_id) if p.job_id else None),
               scenes=[{**ser_scene(db, s), "start": a, "end": b} for s, (a, b) in zip(rows, spans)], length=spans[-1][1] if spans else 0, render=ser_media(db.get(StudioMedia, p.render_id)) if p.render_id else None,
               cover=files.link(p.render_id) + "&part=cover" if p.render_id and p.format == "reel" else "", references=[ser_media(m) for m in (db.get(StudioMedia, i) for i in p.config.get("references") or []) if m],
               music={"id": music.id, "label": music.label} if music else None, own_narration=ser_media(own), reel={"id": reel.id, "status": reel.status} if reel else None,
               children=[ser_project(db, c) for c in db.scalars(select(StudioProject).where(StudioProject.parent_id == p.id).order_by(StudioProject.id)).all()], spent_usd=usage.spent(db, datetime(2000, 1, 1, tzinfo=timezone.utc), p.id))
    return out


def project(db: Session, pid: int) -> StudioProject:
    return need(db.get(StudioProject, pid), "Project")


def working(db: Session, p: StudioProject) -> bool:
    j = db.get(Job, p.job_id) if p.job_id else None
    return j is not None and j.status in ("queued", "running")


def start(db: Session, p: StudioProject, request: Request, kind: str, action: str, **payload) -> dict:
    """One job per project at a time, and a ceiling per person."""
    who = actor(request)
    if working(db, p):
        raise HTTPException(409, "This project is already working on something. Wait for it to finish.")
    _limit(db, who)
    audit(db, who, f"studio_{action}", f"project {p.id}")
    db.commit()
    p.job_id = enqueue(kind, project_id=p.id, user=who, **payload)
    db.commit()
    return {"job_id": p.job_id}


def _limit(db: Session, who: str) -> None:
    recent = db.scalar(select(func.count(AIUsage.id)).where(AIUsage.username == who, AIUsage.at >= datetime.now(timezone.utc) - timedelta(minutes=10))) or 0
    if recent >= 150:
        raise HTTPException(429, "That's a lot of AI requests in 10 minutes. Wait a little and try again.")


def touch(p: StudioProject) -> None:
    p.updated_at = datetime.now(timezone.utc)


# ------------------------------------------------------------------ options, home, files
@router.get("/options")
def options(request: Request, db: Session = Depends(get_db, scope="function")):
    pref = db.get(CreativePreference, actor(request))
    return {**catalog.public(), "max_seconds": get_settings().studio_max_seconds, "preferences": pref.data if pref else {}, "uploads_mb": files.LIMITS, "prices": {"image": usage.image_price()}, "providers": engines(),
            "brands": [{"id": b.id, "name": b.name, "is_default": b.is_default} for b in db.scalars(select(BrandProfile).order_by(BrandProfile.name)).all()],
            "samples": [{"key": f.stem, "title": d["title"], "description": d["description"], "format": d["format"]} for f in sorted(SAMPLES.glob("*.json")) for d in [json.loads(f.read_text())]]}


def engines() -> dict:
    return {"text": {"ready": ai.available(), "engine": llm.engine_label()}, "image": {"ready": images.available(), "engine": images.engine_label() if images.available() else "none"},
            "video": {"ready": xai_video.enabled() and bool(get_settings().xai_api_key), "engine": xai_video.engine_label()}, "voice": {"ready": tts.engine_label() != "none", "engine": tts.engine_label()},
            "transcription": {"ready": bool(get_settings().elevenlabs_api_key), "engine": get_settings().elevenlabs_stt_model}}


@router.put("/preferences")
def save_preferences(body: dict, request: Request, db: Session = Depends(get_db, scope="function")):
    keep = {k: body[k] for k in ("language", "style", "audience", "tone", "duration", "platform", "format") if isinstance(body.get(k), (str, int, float)) and len(str(body[k])) <= 300}
    db.merge(CreativePreference(username=actor(request), data=keep))
    return keep


@public.get("/files/{media_id}")
def get_file(media_id: int, exp: int, sig: str, download: bool = False, part: Literal["cover", ""] = "", db: Session = Depends(get_db, scope="function")):
    """Signed link: works for a limited time and for this file only."""
    if not files.valid(media_id, exp, sig):
        raise HTTPException(403, "This link has expired. Reload the page.")
    m = need(db.get(StudioMedia, media_id), "File")
    key, mime = (m.meta.get("cover_key", ""), "image/jpeg") if part == "cover" else (m.key, m.mime)
    path = storage.local_path(key) if key else None
    if path is None or not path.is_file():
        raise HTTPException(404, "File not found")
    name = re.sub(r"[^\w.-]+", "_", m.name or f"file_{m.id}").strip("_")[:80] + path.suffix
    return FileResponse(path, media_type=mime, filename=name if download else None, headers={"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"})


# ------------------------------------------------------------------ projects
class ProjectIn(BaseModel):
    idea: str = Field(min_length=3, max_length=4000)
    format: Format
    config: dict = {}
    topic: str = Field("", max_length=120)
    brand_id: int | None = None
    write_brief: bool = True


@router.get("/projects")
def list_projects(format: Format | None = None, topic: str | None = None, q: str | None = None, state: Literal["all", "open", "finished"] = "all", min_seconds: int | None = None, page: int = Query(1, ge=1), page_size: int = Query(24, ge=1, le=100), db: Session = Depends(get_db, scope="function")):
    P = StudioProject
    stmt = select(P)
    if format:
        stmt = stmt.where(P.format == format)
    if topic:
        stmt = stmt.where(P.topic == topic)
    if q:
        stmt = stmt.where(or_(P.title.icontains(q, autoescape=True), P.idea.icontains(q, autoescape=True), P.topic.icontains(q, autoescape=True)))
    if state != "all":
        stmt = stmt.where(P.render_id.is_not(None) if state == "finished" else P.render_id.is_(None))
    if min_seconds:
        stmt = stmt.where(P.config["duration"].as_integer() >= min_seconds)
    out = page_of(db, stmt.order_by(P.updated_at.desc(), P.id.desc()), page, page_size, lambda p: ser_project(db, p))
    out["topics"] = [{"topic": t, "projects": n} for t, n in db.execute(select(P.topic, func.count(P.id)).where(P.topic != "").group_by(P.topic).order_by(func.count(P.id).desc()).limit(40)).all()]
    return out


@router.post("/projects")
def create_project(body: ProjectIn, request: Request, db: Session = Depends(get_db, scope="function")):
    try:
        cfg = service.clean_config(body.format, body.config)
    except service.Problem as e:
        raise HTTPException(400, str(e)) from e
    for i in cfg["references"]:
        need(db.get(StudioMedia, i), "Reference file")
    if body.write_brief and not ai.available():
        raise HTTPException(409, "Writing a brief needs an AI provider for text (xAI, Anthropic or OpenAI). Add a key on the server, or start an empty project.")
    brand = body.brand_id if body.brand_id is not None else (b.id if (b := service.default_brand(db)) else None)
    p = StudioProject(title=body.idea.strip()[:120], topic=body.topic.strip(), format=body.format, idea=body.idea.strip(), config=cfg, brand_id=brand or None, audio={}, created_by=actor(request))
    db.add(p)
    db.flush()
    audit(db, actor(request), "studio_project_created", f"project {p.id}", format=p.format)
    if not body.write_brief:
        p.brief, p.brief_status, p.research_status = {"title": p.title, "fields": {"topic": p.title, "concept": p.idea}, "needs_research": False, "questions": []}, "approved", "skipped"
        return ser_project(db, p, True)
    db.commit()
    start(db, p, request, "studio_brief", "brief")
    return ser_project(db, p, True)


@router.post("/samples/{key}")
def open_sample(key: str, request: Request, db: Session = Depends(get_db, scope="function")):
    """A sample is an ordinary project loaded from a data file."""
    path = SAMPLES / f"{key}.json"
    if not re.fullmatch(r"[a-z0-9_-]+", key) or not path.exists():
        raise HTTPException(404, "Sample not found")
    d = json.loads(path.read_text())
    p = StudioProject(title=d["title"], topic=d["topic"], format=d["format"], idea=d["idea"], config=service.clean_config(d["format"], d["config"]), brief=d["brief"], brief_status="approved", research=d["research"], research_status="draft",
                      story=d["story"], audio={**service.DEFAULT_AUDIO, **d["audio"]}, sample=key, created_by=actor(request))
    db.add(p)
    db.flush()
    service.replace_scenes(db, p, d["scenes"])
    return ser_project(db, p, True)


@router.get("/projects/{pid}")
def get_project(pid: int, db: Session = Depends(get_db, scope="function")):
    return ser_project(db, project(db, pid), True)


class ProjectPatch(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=200)
    topic: str | None = Field(None, max_length=120)
    config: dict | None = None
    brief_fields: dict[str, str] | None = None
    story: dict | None = None
    audio: dict | None = None
    brand_id: int | None = None
    clear_brand: bool = False


@router.patch("/projects/{pid}")
def patch_project(pid: int, body: ProjectPatch, db: Session = Depends(get_db, scope="function")):
    p = project(db, pid)
    if body.title:
        p.title = body.title.strip()
    if body.topic is not None:
        p.topic = body.topic.strip()
    if body.config is not None:
        try:
            p.config = service.clean_config(p.format, {**p.config, **body.config})
        except service.Problem as e:
            raise HTTPException(400, str(e)) from e
        for i in p.config["references"]:
            need(db.get(StudioMedia, i), "Reference file")
    if body.brief_fields is not None:
        p.brief = {**p.brief, "fields": {**p.brief.get("fields", {}), **{k: v[:2000] for k, v in body.brief_fields.items() if k in ai.BRIEF_KEYS}}}
    if body.story is not None:
        allowed = {k: body.story[k] for k in ("concept", "hook", "narrative", "ending", "caption") if isinstance(body.story.get(k), str)}
        if isinstance(body.story.get("continuity"), dict):
            allowed["continuity"] = {k: str(v)[:600] for k, v in body.story["continuity"].items() if k in ("characters", "locations", "period", "treatment")}
        if isinstance(body.story.get("hashtags"), list):
            allowed["hashtags"] = [str(t)[:60] for t in body.story["hashtags"]][:30]
        p.story = {**p.story, **allowed}
    if body.audio is not None:
        p.audio = _clean_audio(db, {**_audio(p), **body.audio})
    if body.brand_id:
        p.brand_id = need(db.get(BrandProfile, body.brand_id), "Brand").id
    if body.clear_brand:
        p.brand_id = None
    touch(p)
    return ser_project(db, p, True)


def _clean_audio(db: Session, a: dict) -> dict:
    a = {k: a[k] for k in service.DEFAULT_AUDIO}
    if a["music"] not in (*catalog.MOODS, "none") or a["emotion"] not in catalog.EMOTIONS:
        raise HTTPException(400, "Unknown music or emotion")
    for k, lo, hi in (("music_volume", 0, 1.5), ("voice_volume", 0, 1.5), ("speed", 0.7, 1.2)):
        if not isinstance(a[k], (int, float)) or not lo <= a[k] <= hi:
            raise HTTPException(400, f"{k.replace('_', ' ')} must be from {lo} to {hi}")
    if a["music_id"] and (need(db.get(Asset, a["music_id"]), "Music").kind != "music"):
        raise HTTPException(400, "That file isn't music")
    if a["narration_id"] and need(db.get(StudioMedia, a["narration_id"]), "Narration").kind != "audio":
        raise HTTPException(400, "That file isn't audio")
    rules = a["pronunciation"] if isinstance(a["pronunciation"], list) else []
    a["pronunciation"] = [{"word": str(r.get("word", ""))[:60], "say": str(r.get("say", ""))[:80]} for r in rules if isinstance(r, dict) and r.get("word")][:50]
    a["voice"], a["voice_name"], a["subtitles"] = re.sub(r"[^\w-]", "", str(a["voice"]))[:60], str(a["voice_name"])[:80], bool(a["subtitles"])
    return a


@router.delete("/projects/{pid}")
def delete_project(pid: int, request: Request, db: Session = Depends(get_db, scope="function")):
    p = project(db, pid)
    if working(db, p):
        raise HTTPException(409, "Wait for the current work to finish first")
    audit(db, actor(request), "studio_project_deleted", p.title)
    return {"ok": True, "files_removed": service.delete(db, p)}


@router.post("/projects/{pid}/duplicate")
def duplicate_project(pid: int, request: Request, db: Session = Depends(get_db, scope="function")):
    return ser_project(db, service.duplicate(db, project(db, pid), actor(request)), True)


# ------------------------------------------------------------------ brief, research, story
class BriefIn(BaseModel):
    answers: str = Field("", max_length=2000)
    feedback: str = Field("", max_length=2000)
    format: Format | None = None


@router.post("/projects/{pid}/brief")
def rewrite_brief(pid: int, body: BriefIn, request: Request, db: Session = Depends(get_db, scope="function")):
    p = project(db, pid)
    if body.format and body.format != p.format:
        if service.scenes_of(db, pid):
            raise HTTPException(409, "This project already has a storyboard. Duplicate the idea into a new project to change its format.")
        p.format, p.config = body.format, service.clean_config(body.format, {**p.config, "aspect": catalog.FORMATS[body.format]["aspect"]})
    return start(db, p, request, "studio_brief", "brief", answers=body.answers, feedback=body.feedback)


@router.post("/projects/{pid}/brief/approve")
def approve_brief(pid: int, request: Request, db: Session = Depends(get_db, scope="function")):
    p = project(db, pid)
    if not p.brief.get("fields"):
        raise HTTPException(409, "There is no brief to approve yet")
    p.brief_status = "approved"
    if not p.brief.get("needs_research") and p.research_status == "none":
        p.research_status = "skipped"
    if p.format == "package" and not db.scalar(select(StudioProject.id).where(StudioProject.parent_id == pid).limit(1)):
        for fmt in ("reel", "image", "carousel", "story"):
            cfg = service.clean_config(fmt, {**p.config, "aspect": catalog.FORMATS[fmt]["aspect"], "auto": False})
            db.add(StudioProject(title=f"{p.title}: {catalog.FORMATS[fmt]['label']}"[:200], topic=p.topic, format=fmt, idea=p.idea, config=cfg, brief=p.brief, brief_status="approved", research=p.research, research_status=p.research_status,
                                 brand_id=p.brand_id, parent_id=pid, audio={}, created_by=actor(request)))
    audit(db, actor(request), "studio_brief_approved", f"project {pid}")
    db.flush()
    return ser_project(db, p, True)


@router.post("/projects/{pid}/research")
def run_research(pid: int, request: Request, db: Session = Depends(get_db, scope="function")):
    return start(db, project(db, pid), request, "studio_research", "research")


class FactIn(BaseModel):
    claim: str = Field(min_length=5, max_length=400)
    url: str = Field(pattern=r"^https?://\S+$", max_length=600)


class ResearchPatch(BaseModel):
    use: list[int] | None = None  # positions of the facts to use
    add: FactIn | None = None
    approve: bool = False
    skip: bool = False


@router.patch("/projects/{pid}/research")
def patch_research(pid: int, body: ResearchPatch, request: Request, db: Session = Depends(get_db, scope="function")):
    """Choose facts, add your own with a source, then approve. Nothing factual is written before this."""
    p = project(db, pid)
    r = dict(p.research or {})
    facts = [dict(f) for f in r.get("facts", [])]
    if body.use is not None:
        facts = [{**f, "use": i in body.use} for i, f in enumerate(facts)]
    if body.add:
        facts.append({"claim": body.add.claim, "quote": "", "source": f"Added by {actor(request)}", "url": body.add.url, "use": True, "origin": "person"})
    p.research = {**r, "facts": facts}
    if body.approve:
        p.research_status = "approved"
    if body.skip:
        p.research, p.research_status = {**p.research, "facts": [{**f, "use": False} for f in facts]}, "skipped"
    if body.approve or body.skip:
        audit(db, actor(request), "studio_research_" + ("approved" if body.approve else "skipped"), f"project {pid}", facts=sum(f["use"] for f in p.research["facts"]))
        for child in db.scalars(select(StudioProject).where(StudioProject.parent_id == pid)).all():
            if not service.scenes_of(db, child.id):
                child.research, child.research_status = p.research, p.research_status
    for s in service.scenes_of(db, pid):
        s.warnings = research.warnings(p, service.scene_dict(s))
    return ser_project(db, p, True)


class FeedbackIn(BaseModel):
    feedback: str = Field("", max_length=2000)


@router.post("/projects/{pid}/story")
def write_story(pid: int, body: FeedbackIn, request: Request, db: Session = Depends(get_db, scope="function")):
    p = project(db, pid)
    if p.format in ("image", "package"):
        raise HTTPException(400, "This format has no storyboard")
    if p.brief_status != "approved":
        raise HTTPException(409, "Approve the brief first")
    if p.brief.get("needs_research") and p.research_status not in ("approved", "skipped"):
        raise HTTPException(409, "Check and approve the research first, or continue without factual claims")
    return start(db, p, request, "studio_story", "story", feedback=body.feedback)


# ------------------------------------------------------------------ scenes
class SceneIn(BaseModel):
    title: str | None = Field(None, max_length=160)
    chapter: str | None = Field(None, max_length=160)
    duration: float | None = Field(None, ge=1, le=60)
    narration: str | None = Field(None, max_length=2000)
    visual: str | None = Field(None, max_length=2000)
    image_prompt: str | None = Field(None, max_length=3000)
    video_prompt: str | None = Field(None, max_length=2000)
    camera: str | None = None
    lighting: str | None = Field(None, max_length=600)
    environment: str | None = Field(None, max_length=600)
    characters: str | None = Field(None, max_length=600)
    on_screen_text: str | None = Field(None, max_length=200)
    text_position: Literal["top", "middle", "bottom"] | None = None
    transition: str | None = None
    audio_direction: str | None = Field(None, max_length=600)
    archive_query: str | None = Field(None, max_length=200)
    image_id: int | None = None
    clip_id: int | None = None
    voice_id: int | None = None
    remove: list[Literal["image", "clip", "voice"]] = []


def scene_of(db: Session, sid: int) -> StudioScene:
    return need(db.get(StudioScene, sid), "Scene")


def apply_scene(db: Session, p: StudioProject, s: StudioScene, body: SceneIn) -> None:
    d = body.model_dump(exclude_unset=True, exclude={"remove"})
    if d.get("camera") is not None and d["camera"] not in catalog.CAMERAS or d.get("transition") is not None and d["transition"] not in catalog.TRANSITIONS:
        raise HTTPException(400, "Unknown camera move or transition")
    for k, kind in (("image_id", "image"), ("clip_id", "video"), ("voice_id", "audio")):
        if d.get(k) is not None and need(db.get(StudioMedia, d[k]), "File").kind != kind:
            raise HTTPException(400, f"That file isn't {'an' if kind != 'video' else 'a'} {kind}")
    if d.get("image_id") and d["image_id"] != s.image_id and "clip_id" not in d:
        s.clip_id = None  # the clip was made from the old picture
    for k, v in d.items():
        if v is not None:
            setattr(s, k, v)
    for k in body.remove:
        setattr(s, f"{k}_id", None)
    s.warnings, s.error = research.warnings(p, service.scene_dict(s)), ""
    touch(p)


@router.post("/projects/{pid}/scenes")
def add_scene(pid: int, body: SceneIn, after: int | None = None, db: Session = Depends(get_db, scope="function")):
    """`after` is a scene id; without it the scene goes last."""
    p, rows = project(db, pid), service.scenes_of(db, pid)
    if len(rows) >= 250:
        raise HTTPException(409, "A project can have up to 250 scenes")
    at = next((i + 1 for i, s in enumerate(rows) if s.id == after), len(rows))
    s = StudioScene(project_id=pid, position=at, title="New scene", warnings=[])
    for x in rows[at:]:
        x.position += 1
    db.add(s)
    db.flush()
    apply_scene(db, p, s, body)
    db.flush()
    return ser_project(db, p, True)


@router.patch("/scenes/{sid}")
def patch_scene(sid: int, body: SceneIn, db: Session = Depends(get_db, scope="function")):
    s = scene_of(db, sid)
    apply_scene(db, project(db, s.project_id), s, body)
    db.flush()
    return ser_scene(db, s)


@router.delete("/scenes/{sid}")
def delete_scene(sid: int, request: Request, db: Session = Depends(get_db, scope="function")):
    s = scene_of(db, sid)
    p = project(db, s.project_id)
    service.snapshot(db, p, f"Before deleting scene {s.position + 1}", actor(request))
    db.delete(s)
    db.flush()
    for i, x in enumerate(service.scenes_of(db, p.id)):
        x.position = i
    touch(p)
    db.flush()
    return ser_project(db, p, True)


class OrderIn(BaseModel):
    ids: list[int]


@router.put("/projects/{pid}/order")
def reorder(pid: int, body: OrderIn, db: Session = Depends(get_db, scope="function")):
    p, rows = project(db, pid), {s.id: s for s in service.scenes_of(db, pid)}
    if sorted(body.ids) != sorted(rows):
        raise HTTPException(400, "Send every scene once")
    for i, sid in enumerate(body.ids):
        rows[sid].position = i
    touch(p)
    db.flush()
    return ser_project(db, p, True)


@router.post("/scenes/{sid}/rewrite")
def rewrite_scene(sid: int, body: FeedbackIn, request: Request, db: Session = Depends(get_db, scope="function")):
    s = scene_of(db, sid)
    return start(db, project(db, s.project_id), request, "studio_scene", "scene_rewrite", scene_id=sid, instruction=body.feedback)


# ------------------------------------------------------------------ media generation and cost
class MediaIn(BaseModel):
    what: Literal["images", "clips", "voices"]
    scene_ids: list[int] | None = None


def _targets(db: Session, p: StudioProject, body: MediaIn) -> list[StudioScene]:
    rows = service.scenes_of(db, p.id)
    if body.scene_ids is not None:
        got = [s for s in rows if s.id in body.scene_ids]
        if len(got) != len(set(body.scene_ids)):
            raise HTTPException(400, "Unknown scene")
        return got
    return [s for s in rows if not (s.image_id if body.what == "images" else s.clip_id or not s.image_id if body.what == "clips" else s.voice_id or not s.narration.strip())]


@router.post("/projects/{pid}/estimate")
def estimate(pid: int, body: MediaIn, db: Session = Depends(get_db, scope="function")):
    """What a generation would cost at list price. Shown before anything expensive starts."""
    p = project(db, pid)
    rows = _targets(db, p, body)
    if body.what == "images":
        each, engine, detail = [usage.image_price()] * len(rows), images.engine_label(), f"{len(rows)} pictures"
    elif body.what == "clips":
        secs = [service.clip_seconds(s, db.get(StudioMedia, s.voice_id).duration if s.voice_id else None) for s in rows]
        each, engine, detail = [usage.clip_price(x) for x in secs], xai_video.engine_label(), f"{len(rows)} clips, {sum(secs)} seconds"
    else:
        each, engine, detail = [usage.voice_price(len(s.narration)) for s in rows], tts.engine_label(), f"{sum(len(s.narration) for s in rows):,} characters"
    known = all(x is not None for x in each)
    return {"count": len(rows), "usd": round(sum(each), 3) if known else None, "engine": engine, "detail": detail,
            "note": "Estimate from list prices, before tax." if known else "This provider's price isn't known to the app. Check it on the provider's site."}


@router.post("/projects/{pid}/media")
def make_media(pid: int, body: MediaIn, request: Request, db: Session = Depends(get_db, scope="function")):
    p = project(db, pid)
    if not _targets(db, p, body):
        raise HTTPException(409, "Nothing left to make. Choose a scene to make it again.")
    state = engines()[{"images": "image", "clips": "video", "voices": "voice"}[body.what]]
    if not state["ready"]:
        raise HTTPException(409, {"images": "Connect an image provider first, upload pictures, or use archive photos.", "clips": "AI video isn't connected. Scenes will use camera moves, or you can upload clips.",
                                  "voices": "Connect a voice provider first, or upload your own narration."}[body.what])
    return start(db, p, request, "studio_media", body.what, what=body.what, scene_ids=body.scene_ids)


@router.post("/projects/{pid}/render")
def make_render(pid: int, request: Request, db: Session = Depends(get_db, scope="function")):
    p = project(db, pid)
    lacking = [str(s.position + 1) for s in service.scenes_of(db, pid) if not s.image_id and not s.clip_id]
    if lacking or not service.scenes_of(db, pid):
        raise HTTPException(409, f"These scenes have no picture or clip yet: {', '.join(lacking)}" if lacking else "Add at least one scene first")
    return start(db, p, request, "studio_render", "render")


# ------------------------------------------------------------------ uploads and archive
@router.post("/uploads")
def upload(request: Request, file: UploadFile = File(...), role: Literal["reference", "logo", "scene_image", "scene_clip", "scene_voice", "narration", "script"] = Form("reference"), rights: bool = Form(False), project_id: int | None = Form(None),
           scene_id: int | None = Form(None), db: Session = Depends(get_db, scope="function")):
    if not rights:
        raise HTTPException(400, "Confirm that you own this file or may use it")
    if project_id:
        project(db, project_id)
    data = file.file.read(max(files.LIMITS.values()) * 1_000_000 + 1)
    try:
        m = files.ingest(db, data, file.filename or "file", role=role, user=actor(request), project_id=project_id, scene_id=scene_id)
    except files.UploadError as e:
        raise HTTPException(400, str(e)) from e
    want = {"logo": "image", "scene_image": "image", "scene_clip": "video", "scene_voice": "audio", "narration": "audio", "script": "document"}.get(role)
    if want and m.kind != want:
        files.remove(db, m)
        raise HTTPException(400, f"Choose {'an' if want in ('image', 'audio') else 'a'} {want} file here")
    if scene_id and role.startswith("scene_"):
        s = scene_of(db, scene_id)
        apply_scene(db, project(db, s.project_id), s, SceneIn(**{{"scene_image": "image_id", "scene_clip": "clip_id", "scene_voice": "voice_id"}[role]: m.id}))
    if project_id and role in ("reference", "script"):
        p = project(db, project_id)
        p.config = {**p.config, "references": [*(p.config.get("references") or []), m.id][-10:]}
    if project_id and role == "narration":
        p = project(db, project_id)
        p.audio = {**_audio(p), "narration_id": m.id}
    audit(db, actor(request), "studio_upload", f"file {m.id}", role=role, kind=m.kind)
    return {**ser_media(m), "text": m.meta.get("text", "")[:2000]}


@router.get("/archive")
def search_archive(q: str = Query(min_length=2, max_length=200)):
    """Real photographs on Wikimedia Commons whose licence allows commercial use."""
    try:
        return {"items": archive.search(q), "note": "Check that the photo really shows what you need. The credit is added to your video and caption automatically."}
    except SourceError as e:
        raise HTTPException(502, str(e)) from e
    except Exception as e:  # noqa: BLE001 - network trouble, shown plainly
        raise HTTPException(502, f"Wikimedia Commons couldn't be read ({type(e).__name__})") from e


class ArchiveIn(BaseModel):
    page_id: int
    scene_id: int | None = None
    project_id: int | None = None


@router.post("/archive")
def use_archive(body: ArchiveIn, request: Request, db: Session = Depends(get_db, scope="function")):
    try:
        img, row = archive.fetch(body.page_id)
    except SourceError as e:
        raise HTTPException(502, str(e)) from e
    s = scene_of(db, body.scene_id) if body.scene_id else None
    m = files.save_image(db, img, origin="archive", project_id=s.project_id if s else body.project_id, scene_id=body.scene_id, provider="Wikimedia Commons", created_by=actor(request), name=row["title"][:200],
                         meta={k: row[k] for k in ("title", "author", "license", "license_url", "page", "date", "share_alike")})
    if s:
        apply_scene(db, project(db, s.project_id), s, SceneIn(image_id=m.id))
    return ser_media(m)


@router.get("/media")
def list_media(kind: Literal["image", "video", "audio", "document", "render", "export"] | None = None, project_id: int | None = None, scene_id: int | None = None, loose: bool = False, page: int = Query(1, ge=1), page_size: int = Query(24, ge=1, le=100),
               db: Session = Depends(get_db, scope="function")):
    """The media library, including earlier generations of a scene."""
    M = StudioMedia
    stmt = select(M)
    for col, v in ((M.kind, kind), (M.project_id, project_id), (M.scene_id, scene_id)):
        if v is not None:
            stmt = stmt.where(col == v)
    if loose:
        stmt = stmt.where(M.origin.in_(["generated", "composed", "archive"]), M.scene_id.is_(None))
    return page_of(db, stmt.order_by(M.id.desc()), page, page_size, ser_media)


@router.delete("/media/{mid}")
def delete_media(mid: int, request: Request, db: Session = Depends(get_db, scope="function")):
    m = need(db.get(StudioMedia, mid), "File")
    if files.in_use(db, mid):
        raise HTTPException(409, "This file is used in a project, a brand or a saved version")
    audit(db, actor(request), "studio_file_deleted", m.name)
    files.remove(db, m)
    return {"ok": True}


@router.post("/media/{mid}/transcribe")
def transcribe(mid: int, request: Request, db: Session = Depends(get_db, scope="function")):
    m = need(db.get(StudioMedia, mid), "File")
    if m.kind not in ("audio", "video"):
        raise HTTPException(400, "Choose an audio or video file")
    try:
        text = tts.transcribe(storage.local_path(m.key).read_bytes(), Path(m.key).name)
    except tts.TTSError as e:
        raise problem(e) from e
    usage.record("voice", "elevenlabs:transcription", m.project_id, actor(request), units=m.duration or 0, unit="second")
    m.meta = {**m.meta, "text": text}
    return {"text": text}


# ------------------------------------------------------------------ voices and music
@router.get("/voices")
def voices():
    try:
        return {"items": tts.list_voices(), "engine": tts.engine_label(), "default": get_settings().elevenlabs_voice_id}
    except tts.TTSError as e:
        return {"items": [], "engine": tts.engine_label(), "default": get_settings().elevenlabs_voice_id, "problem": str(e)}


class PreviewIn(BaseModel):
    text: str = Field(min_length=1, max_length=300)
    language: str = "en"
    voice: str = Field("", max_length=60, pattern=r"^[\w-]*$")
    speed: float = Field(1.0, ge=0.7, le=1.2)
    emotion: str = "natural"
    pronunciation: list[dict] = []


@router.post("/voices/preview")
def preview_voice(body: PreviewIn, request: Request, db: Session = Depends(get_db, scope="function")):
    if body.language not in catalog.LANGUAGES or body.emotion not in catalog.EMOTIONS:
        raise HTTPException(400, "Unknown language or emotion")
    _limit(db, actor(request))
    try:
        return Response(service.temp_voice(body.text, body.model_dump(), body.language, actor(request), None), media_type="audio/mpeg")
    except (service.Problem, usage.BudgetReached) as e:
        raise problem(e) from e


# ------------------------------------------------------------------ image studio
class ImageIn(BaseModel):
    prompt: str = Field(min_length=3, max_length=3000)
    project_id: int | None = None
    edit_of: int | None = None
    aspect: str = "4:5"
    resolution: str = "1k"
    count: int = Field(1, ge=1, le=4)
    style: str = "cinematic"
    custom_style: str = Field("", max_length=300)
    lighting: str = Field("", max_length=60)
    palette: str = Field("", max_length=60)
    composition: str = Field("", max_length=60)
    references: list[int] = Field([], max_length=5)


@router.post("/images")
def create_images(body: ImageIn, request: Request, db: Session = Depends(get_db, scope="function")):
    """Pictures straight from a request. No script, storyboard or project needed."""
    if body.style not in catalog.STYLES or body.aspect not in catalog.ASPECTS or body.resolution not in catalog.RESOLUTIONS:
        raise HTTPException(400, "Unknown style, shape or resolution")
    if not images.available():
        raise HTTPException(409, "Connect an image provider (xAI or OpenAI) on the server to make pictures.")
    o = body.model_dump(exclude={"prompt", "project_id", "edit_of"})
    for i in [*body.references, *([body.edit_of] if body.edit_of else [])]:
        if need(db.get(StudioMedia, i), "Picture").kind != "image":
            raise HTTPException(400, "References must be pictures")
    if body.project_id:
        return start(db, project(db, body.project_id), request, "studio_images", "images", prompt=body.prompt, options=o, edit_of=body.edit_of)
    _limit(db, actor(request))
    return {"job_id": enqueue("studio_images", project_id=None, user=actor(request), prompt=body.prompt, options=o, edit_of=body.edit_of)}


@router.post("/images/estimate")
def estimate_images(count: int = Query(1, ge=1, le=4)):
    p = usage.image_price()
    return {"usd": round(p * count, 3) if p is not None else None, "engine": images.engine_label()}


class ImproveIn(BaseModel):
    prompt: str = Field(min_length=3, max_length=3000)
    language: str = "en"
    project_id: int | None = None


@router.post("/images/improve")
def improve_prompt(body: ImproveIn, request: Request, db: Session = Depends(get_db, scope="function")):
    if body.language not in catalog.LANGUAGES:
        raise HTTPException(400, "Unknown language")
    _limit(db, actor(request))
    try:
        return ai.image_idea(db, project(db, body.project_id) if body.project_id else None, body.prompt, actor(request), body.language)
    except (ai.AIError, usage.BudgetReached) as e:
        raise problem(e) from e


class Layer(BaseModel):
    text: str = Field("", max_length=400)
    position: Literal["top", "middle", "bottom"] = "bottom"
    size: Literal["small", "medium", "large"] = "medium"
    color: str = Field("", pattern=r"^(#[0-9a-fA-F]{6})?$")
    box: bool = False


class ComposeIn(BaseModel):
    layers: list[Layer] = Field([], max_length=8)
    aspect: str | None = None
    brand_id: int | None = None
    logo_id: int | None = None
    logo_position: Literal["top_left", "top_right", "bottom_left", "bottom_right"] = "top_right"
    ai_label: bool = False
    save: bool = False


@router.post("/media/{mid}/compose")
def compose(mid: int, body: ComposeIn, request: Request, db: Session = Depends(get_db, scope="function")):
    """Add exact text and a logo. With save=false it returns a preview picture only."""
    m = need(db.get(StudioMedia, mid), "Picture")
    if m.kind != "image":
        raise HTTPException(400, "Choose a picture")
    src = cv2.imread(str(storage.local_path(m.key)), cv2.IMREAD_COLOR)
    size = images.ASPECTS.get(body.aspect or "") or (m.width, m.height)
    b = need(db.get(BrandProfile, body.brand_id), "Brand") if body.brand_id else None
    logo = db.get(StudioMedia, body.logo_id or (b.logo_id if b else 0) or 0)
    look = render.Look(size=size, text_color=(b.colors or ["#ffffff"])[0] if b else "#ffffff", logo=str(storage.local_path(logo.key)) if logo else None, logo_position=body.logo_position)
    note = f"Photo: {m.meta.get('author', '')}, {m.meta.get('license', '')}" if m.origin == "archive" else "AI-generated image" if body.ai_label else ""
    out = render.compose(src, size, [x.model_dump() for x in body.layers], look, note)
    if not body.save:
        k = min(1.0, 900 / max(out.shape[:2]))
        return Response(cv2.imencode(".jpg", cv2.resize(out, None, fx=k, fy=k, interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 82])[1].tobytes(), media_type="image/jpeg")
    return ser_media(files.save_image(db, out, origin="composed", project_id=m.project_id, parent_id=m.id, name=m.name, prompt=m.prompt, provider=m.provider, created_by=actor(request), meta={"layers": [x.model_dump() for x in body.layers]}))


@router.post("/media/{mid}/enlarge")
def enlarge(mid: int, request: Request, db: Session = Depends(get_db, scope="function")):
    """Doubles the size with a sharp resize. It adds no new detail; the connected providers offer no AI upscaler."""
    m = need(db.get(StudioMedia, mid), "Picture")
    if m.kind != "image" or max(m.width, m.height) * 2 > 8192:
        raise HTTPException(400, "This file can't be made larger")
    img = cv2.resize(cv2.imread(str(storage.local_path(m.key)), cv2.IMREAD_COLOR), None, fx=2, fy=2, interpolation=cv2.INTER_LANCZOS4)
    img = cv2.addWeighted(img, 1.35, cv2.GaussianBlur(img, (0, 0), 1.6), -0.35, 0)
    return ser_media(files.save_image(db, img, origin=m.origin, project_id=m.project_id, parent_id=m.id, name=f"{m.name} 2x"[:200], prompt=m.prompt, provider=m.provider, created_by=actor(request), meta={**m.meta, "enlarged": 2}))


class MoveIn(BaseModel):
    project_id: int | None = None
    new_project: str = Field("", max_length=200)


@router.post("/media/{mid}/save-to-project")
def save_to_project(mid: int, body: MoveIn, request: Request, db: Session = Depends(get_db, scope="function")):
    m = need(db.get(StudioMedia, mid), "Picture")
    if body.project_id:
        p = project(db, body.project_id)
    else:
        title = body.new_project.strip() or m.prompt[:80] or "Pictures"
        p = StudioProject(title=title, format="image", idea=m.prompt or title, config=service.clean_config("image", {}), brief={"title": title, "fields": {"topic": title, "concept": m.prompt}, "needs_research": False, "questions": []}, brief_status="approved",
                          research_status="skipped", audio={}, created_by=actor(request))
        db.add(p)
        db.flush()
    m.project_id = p.id
    touch(p)
    return {"project_id": p.id, "title": p.title}


# ------------------------------------------------------------------ versions, export, publishing
@router.get("/projects/{pid}/versions")
def versions(pid: int, db: Session = Depends(get_db, scope="function")):
    project(db, pid)
    return [{"id": v.id, "label": v.label, "scenes": len(v.snapshot.get("scenes", [])), "created_by": v.created_by, "created_at": iso(v.created_at)}
            for v in db.scalars(select(StudioVersion).where(StudioVersion.project_id == pid).order_by(StudioVersion.id.desc())).all()]


class VersionIn(BaseModel):
    label: str = Field("Saved by hand", min_length=1, max_length=160)


@router.post("/projects/{pid}/versions")
def save_version(pid: int, body: VersionIn, request: Request, db: Session = Depends(get_db, scope="function")):
    return {"id": service.snapshot(db, project(db, pid), body.label, actor(request)).id}


@router.post("/projects/{pid}/versions/{vid}/restore")
def restore_version(pid: int, vid: int, request: Request, db: Session = Depends(get_db, scope="function")):
    p, v = project(db, pid), need(db.get(StudioVersion, vid), "Version")
    if v.project_id != pid:
        raise HTTPException(404, "Version not found")
    if working(db, p):
        raise HTTPException(409, "Wait for the current work to finish first")
    service.restore(db, p, v, actor(request))
    return ser_project(db, p, True)


@router.get("/projects/{pid}/subtitles")
def subtitles(pid: int, db: Session = Depends(get_db, scope="function")):
    p = project(db, pid)
    m = db.get(StudioMedia, p.render_id) if p.render_id else None
    if m is None or not m.meta.get("srt"):
        raise HTTPException(404, "Make a video with narration first")
    return Response(m.meta["srt"], media_type="application/x-subrip", headers={"Content-Disposition": f'attachment; filename="subtitles_{pid}.srt"'})


class SendIn(BaseModel):
    caption: str = Field("", max_length=2200)
    hashtags: list[str] = Field([], max_length=30)


@router.post("/projects/{pid}/send")
def send(pid: int, body: SendIn, request: Request, db: Session = Depends(get_db, scope="function")):
    """To the approval queue. After approval it can be scheduled or published to Instagram as usual."""
    p = project(db, pid)
    try:
        reel = service.send_to_approval(db, p, body.caption, body.hashtags, actor(request))
    except service.Problem as e:
        raise problem(e) from e
    p.story = {**p.story, "caption": body.caption, "hashtags": body.hashtags}
    audit(db, actor(request), "studio_sent_for_approval", f"project {pid}", reel=reel.id)
    return {"reel_id": reel.id, "status": reel.status}


# ------------------------------------------------------------------ brand kit
class BrandIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    tagline: str = Field("", max_length=200)
    tone: str = Field("", max_length=600)
    colors: list[str] = Field(["#ffffff", "#a78bfa"], max_length=6)
    logo_id: int | None = None
    logo_position: Literal["top_left", "top_right", "bottom_left", "bottom_right"] = "top_right"
    is_default: bool = False


def ser_brand(db: Session, b: BrandProfile) -> dict:
    return {"id": b.id, "name": b.name, "tagline": b.tagline, "tone": b.tone, "colors": b.colors, "logo_id": b.logo_id, "logo": files.link(b.logo_id), "logo_position": b.logo_position, "is_default": b.is_default}


@router.get("/brands")
def brands(db: Session = Depends(get_db, scope="function")):
    return [ser_brand(db, b) for b in db.scalars(select(BrandProfile).order_by(BrandProfile.name)).all()]


def _set_brand(db: Session, b: BrandProfile, body: BrandIn) -> dict:
    if any(not re.fullmatch(r"#[0-9a-fA-F]{6}", c) for c in body.colors):
        raise HTTPException(400, "Colours look like #1a2b3c")
    if body.logo_id and need(db.get(StudioMedia, body.logo_id), "Logo").kind != "image":
        raise HTTPException(400, "The logo must be a picture")
    if body.is_default:
        for x in db.scalars(select(BrandProfile)).all():
            x.is_default = False
    for k, v in body.model_dump().items():
        setattr(b, k, v)
    db.add(b)
    db.flush()
    return ser_brand(db, b)


@router.post("/brands")
def add_brand(body: BrandIn, db: Session = Depends(get_db, scope="function")):
    return _set_brand(db, BrandProfile(name=body.name), body)


@router.put("/brands/{bid}")
def edit_brand(bid: int, body: BrandIn, db: Session = Depends(get_db, scope="function")):
    return _set_brand(db, need(db.get(BrandProfile, bid), "Brand"), body)


@router.delete("/brands/{bid}")
def delete_brand(bid: int, request: Request, db: Session = Depends(get_db, scope="function")):
    b = need(db.get(BrandProfile, bid), "Brand")
    for p in db.scalars(select(StudioProject).where(StudioProject.brand_id == bid)).all():
        p.brand_id = None
    audit(db, actor(request), "brand_deleted", b.name)
    db.delete(b)
    return {"ok": True}


# ------------------------------------------------------------------ providers and usage
@router.get("/spending")
def read_spending(start: str | None = Query(None, alias="from", pattern=r"^\d{4}-\d{2}-\d{2}$"), end: str | None = Query(None, alias="to", pattern=r"^\d{4}-\d{2}-\d{2}$"), db: Session = Depends(get_db, scope="function")):
    """All money spent on outside services, by the whole app. Without dates the tables cover all time."""
    zone = ZoneInfo(get_settings().timezone)
    try:
        a = datetime.fromisoformat(start).replace(tzinfo=zone).astimezone(timezone.utc) if start else None
        b = (datetime.fromisoformat(end).replace(tzinfo=zone) + timedelta(days=1)).astimezone(timezone.utc) if end else None
    except ValueError as e:
        raise HTTPException(400, "Unknown date") from e
    return usage.spending(db, a, b)


@router.get("/usage")
def read_usage(db: Session = Depends(get_db, scope="function")):
    s = provider_status()
    return {**usage.spending(db), "recent_failures": usage.recent_failures(db), "providers": engines(), "warnings": s["warnings"], "prices": {"image_usd": usage.image_price(), "clip_second_usd": round((usage.clip_price(10) - usage.CLIP_IMAGE_FEE) / 10, 3) if usage.clip_price(10) else None,
                                                                                         "voice_1000_characters_usd": usage.voice_price(1000)}}


@router.post("/health/{kind}")
def health(kind: Literal["text", "image", "video", "voice"], request: Request, db: Session = Depends(get_db, scope="function")):
    """Real checks. Text and image make one small paid call; voice only lists voices."""
    manager(request)
    _limit(db, actor(request))
    who = actor(request)
    try:
        if kind == "text":
            ai.ask('Return {"status": "OK"}', None, who)
            return {"ok": True, "message": f"{llm.engine_label()} answered"}
        if kind == "image":
            service.paid_image("A single red apple on a white table", "1:1", "1k", [], None, who)
            return {"ok": True, "message": f"{images.engine_label()} made a test picture"}
        if kind == "voice":
            n = len(tts.list_voices())
            return {"ok": n > 0, "message": f"{n} voices found" if n else "No voice provider is connected"}
        ready = engines()["video"]["ready"]
        return {"ok": ready, "message": f"{xai_video.engine_label()} is set up. It uses the same key as Grok pictures; the first clip is the real test." if ready else "Set VIDEO_PROVIDER=xai and XAI_API_KEY on the server"}
    except (ai.AIError, images.ImageError, tts.TTSError, usage.BudgetReached) as e:
        return {"ok": False, "message": str(e)}


@router.get("/jobs/{jid}")
def job(jid: int, db: Session = Depends(get_db, scope="function")):
    j = need(db.get(Job, jid), "Job")
    if not j.kind.startswith("studio_"):
        raise HTTPException(404, "Job not found")
    return ser_job(j)
