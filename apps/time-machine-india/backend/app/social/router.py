"""REST API for social accounts, publishing, calendar, queue and analytics. Every query is limited to accounts the person may use."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Literal
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .. import storage
from ..config import get_settings
from ..db import get_db
from ..jobs import enqueue
from ..models import Job, PublishJob, PublishStatus, Reel, ReelStatus
from ..services import scheduler
from ..services.approvals import current_approval
from ..services.providers.images import ASPECTS
from ..studio import ai, usage
from ..studio import files as studio_files
from ..studio.models import StudioMedia, StudioProject
from ..studio.router import ser_job, ser_media
from ..trends.router import iso, page_of
from ..trends.util import audit, now, utc
from . import apps, engine, ingest, manager, platforms, service, stats
from .access import Me, account, account_ids, instagram_ids, me, publication, target, visible_publications
from .adapters import ADAPTERS, SocialError
from .models import Publication, PublicationLog, PublicationTarget, SocialAccount, SocialNotice, SocialReport

router = APIRouter(prefix="/api/social", tags=["Social publishing"])
callback_router = APIRouter(prefix="/api/social", tags=["Social publishing"])
Platform = Literal["instagram", "youtube", "facebook"]


def bad(e: Exception, code: int = 409) -> HTTPException:
    return HTTPException(code, str(e))


# ------------------------------------------------------------------ output
def ser_account(a: SocialAccount, who: Me) -> dict:
    left = engine.expiring(a)
    status = "disconnected" if not a.active else "needs_reauth" if a.reauth_required or (left is not None and left < 0) else "limited" if not a.can_publish else "problem" if a.last_error else "connected"
    return {"id": a.id, "platform": a.platform, "platform_label": platforms.LABELS[a.platform], "ig_id": a.ig_id, "name": a.name, "label": a.label, "handle": a.handle, "account_type": a.account_type, "avatar_url": a.avatar_url, "url": a.url, "status": status, "active": a.active,
            "access": "Signs itself in again" if a.platform == "youtube" else "Doesn't expire" if left is None else f"{left} days left" if left >= 0 else "Expired", "expires_at": iso(a.expires_at) if a.platform != "youtube" else None, "can_publish": a.active and a.can_publish and not a.reauth_required,
            "problem": a.problem or a.last_error, "is_default": a.is_default, "shared": a.shared, "mine": a.owner == who.id, "owner_name": a.owner_name or "the team", "can_manage": a.owner == who.id or (a.shared and who.manager), "daily_limit": a.daily_limit, "defaults": a.defaults or {}, "stats": a.stats or {},
            "metrics": stats.METRICS[a.platform], "formats": list(platforms.RULES[a.platform]), "connected_at": iso(a.connected_at), "last_sync_at": iso(a.last_sync_at)}


def brief_account(a: SocialAccount) -> dict:
    return {"id": a.id, "platform": a.platform, "platform_label": platforms.LABELS[a.platform], "name": a.label or a.name, "handle": a.handle, "avatar_url": a.avatar_url, "active": a.active}


def _local(dt: datetime | None, tz: str) -> str | None:
    return f"{utc(dt).astimezone(ZoneInfo(tz)):%Y-%m-%dT%H:%M}" if dt else None


def can_edit(t: PublicationTarget, who: Me) -> bool:
    return t.publication.owner == who.id or t.account.owner == who.id or who.manager


def ser_target(db: Session, t: PublicationTarget, who: Me, full: bool = False) -> dict:
    p = t.publication
    waiting = t.status == "queued" and t.last_error
    thumb = p.cover_id or p.media[0]
    out = {"id": f"t{t.id}", "target_id": t.id, "publication_id": p.id, "link": f"/publish/{p.id}", "title": p.title, "kind": p.kind, "format": t.format, "format_label": platforms.FORMATS[t.format], "account": brief_account(t.account), "status": t.status, "scheduled_at": iso(t.scheduled_at), "local": _local(t.published_at or t.scheduled_at, t.timezone),
           "timezone": t.timezone, "next_attempt_at": iso(t.next_attempt_at) if waiting else None, "attempts": t.attempts, "progress": t.progress, "error": t.last_error, "note": t.note, "permalink": t.permalink, "published_at": iso(t.published_at), "thumb": studio_files.link(thumb), "unclear": bool((t.state or {}).get("unclear")),
           "can_edit": can_edit(t, who), "started": t.claimed_at is not None or bool({"container", "video", "session", "photos", "children"} & set(t.state or {}))}
    if full:
        files = [db.get(StudioMedia, i) for i in (t.media_override or p.media)]
        out |= {"fields": t.fields, "override": [ser_media(m) for m in files if m] if t.media_override else None, "formats": service.next_formats(p, t.account), "aspects": platforms.RULES[t.account.platform][t.format].aspects, "review": service.review(db, t) if t.status in ("draft", "scheduled", "queued", "failed", "cancelled", "needs_reauth") else None,
                "log": [{"at": iso(x.at), "event": x.event, "detail": x.detail} for x in db.scalars(select(PublicationLog).where(PublicationLog.target_id == t.id).order_by(PublicationLog.id)).all()], "metrics": t.stats or {}, "stats_at": iso(t.stats_at)}
    return out


def ser_publication(db: Session, p: Publication, who: Me) -> dict:
    ids = account_ids(db, who)
    media = [db.get(StudioMedia, i) for i in p.media]
    return {"id": p.id, "title": p.title, "text": p.text, "kind": p.kind, "source": p.source, "media": [ser_media(m) for m in media if m], "cover": ser_media(db.get(StudioMedia, p.cover_id)) if p.cover_id else None, "ai_generated": p.ai_generated, "owner_name": p.owner_name, "mine": p.owner == who.id, "confirmed_by": p.confirmed_by,
            "confirmed_at": iso(p.confirmed_at), "created_at": iso(p.created_at), "job": ser_job(db.get(Job, p.job_id) if p.job_id else None), "targets": [ser_target(db, t, who, True) for t in p.targets if p.owner == who.id or t.account_id in ids]}


SERIES_STATUS = {"publishing": "publishing", "retry_wait": "queued"}


def ser_series(db: Session, j: PublishJob, a: SocialAccount, who: Me) -> dict:
    """A reel scheduled from the series pages, in the same shape as the rest of the queue."""
    r = db.get(Reel, j.reel_id)
    return {"id": f"p{j.id}", "target_id": None, "publication_id": None, "link": f"/reels/{j.reel_id}", "title": r.title, "kind": "video", "format": "reel", "format_label": "Reel", "account": brief_account(a), "status": SERIES_STATUS.get(j.status, j.status), "scheduled_at": iso(j.scheduled_at), "local": _local(j.published_at or j.scheduled_at, j.timezone),
            "timezone": j.timezone, "next_attempt_at": iso(j.next_attempt_at) if j.status == "retry_wait" else None, "attempts": j.attempts, "progress": 100 if j.status == "published" else 0, "error": j.last_error, "note": "", "permalink": j.permalink, "published_at": iso(j.published_at), "thumb": storage.studio_url(r.cover_key), "unclear": False,
            "can_edit": True, "started": j.status == "publishing"}


# ------------------------------------------------------------------ settings and connecting
@router.get("/options")
def options(db: Session = Depends(get_db, scope="function")):
    return {**platforms.public(), "aspects": {k: f"{w} x {h}" for k, (w, h) in ASPECTS.items()}, "connect": {p: ADAPTERS[p].ready(db) for p in ADAPTERS}, "ai": ai.available(), "timezone": get_settings().timezone, "max_upload_mb": get_settings().social_max_upload_mb, "piece": ingest.PIECE, "queue_times": service.QUEUE_TIMES}


@router.get("/apps/{platform}")
def read_app(platform: Literal["youtube", "facebook"], request: Request, db: Session = Depends(get_db, scope="function")):
    return apps.view(db, platform, request)


class AppIn(BaseModel):
    client_id: str | None = Field(None, max_length=200)
    client_secret: str | None = Field(None, max_length=200)
    config_id: str | None = Field(None, max_length=2000)


@router.put("/apps/{platform}")
def save_app(platform: Literal["youtube", "facebook"], body: AppIn, request: Request, db: Session = Depends(get_db, scope="function")):
    who = me(request)
    if not who.manager:
        raise HTTPException(403, "Changing connections needs manager access")
    try:
        apps.save(db, platform, who.name, body.client_id, body.client_secret, body.config_id)
    except ValueError as e:
        raise bad(e, 422) from e
    except Exception as e:  # noqa: BLE001 - encryption key missing
        raise bad(e) from e
    audit(db, who.name, "social_app_saved", platform)
    return apps.view(db, platform, request)


@router.post("/connect/{platform}")
def connect(platform: Literal["youtube", "facebook"], request: Request, reconnect: int | None = None, db: Session = Depends(get_db, scope="function")):
    who = me(request)
    if reconnect:
        account(db, reconnect, who, manage=True)
    try:
        return {"url": service.begin(db, platform, who, apps.redirect_uri(platform, request), reconnect)}
    except service.Problem as e:
        raise bad(e) from e


@callback_router.get("/callback/{platform}")
def callback(platform: Literal["youtube", "facebook"], request: Request, code: str = "", state: str = "", error: str = "", error_description: str = "", error_reason: str = "", db: Session = Depends(get_db, scope="function")):
    """Google and Meta send the browser back here. On the platform the gateway has already checked who is signed in."""
    def back(**q):
        return RedirectResponse(f"{apps.base_url(request) if get_settings().platform_app else get_settings().web_origin.rstrip('/')}/accounts?{urlencode(q)}", status_code=303)
    who = None
    if request.headers.get("x-platform-assertion"):
        from ..security import require_api_token

        request.scope["method"] = "POST"  # someone with read-only access may not connect accounts
        try:
            require_api_token(request, None, None)
        finally:
            request.scope["method"] = "GET"
        who = me(request)
    elif get_settings().platform_app:
        return back(error="Sign in to the platform, then connect the account again.")
    try:
        st = service.take_state(db, platform, state, who)
    except service.Problem as e:
        return back(error=str(e))
    db.commit()  # the state is used up whatever happens next
    if error or not code:
        return back(error="The connection was cancelled." if "denied" in f"{error}{error_reason}" else error_description or error or "No permission was given.")
    try:
        found = ADAPTERS[platform].connect(db, code, st.verifier, st.redirect_uri)
        saved, refused = service.store(db, platform, found, st.owner, st.owner_name)
    except SocialError as e:
        return back(error=str(e))
    except Exception as e:  # noqa: BLE001 - never show a raw error page after a sign-in
        db.rollback()
        return back(error=f"The connection couldn't be saved ({type(e).__name__}). Try again.")
    if st.expected_account_id and st.expected_account_id not in [a.id for a in saved]:
        x = db.get(SocialAccount, st.expected_account_id)
        refused.append(f"You chose a different account, so {x.name if x else 'the old one'} still needs signing in.")
    for a in saved:
        audit(db, st.owner_name, "social_connected", f"{platform} {a.name}")
    q = {}
    if saved:
        q["connected"] = ", ".join(a.name for a in saved)
    if refused:
        q["warning" if saved else "error"] = " ".join(refused)
    return back(**q)


# ------------------------------------------------------------------ accounts
@router.get("/accounts")
def accounts(request: Request, db: Session = Depends(get_db, scope="function")):
    who = me(request)
    return {"items": [ser_account(a, who) for a in service.visible_accounts(db, who)], "limit": get_settings().social_accounts_per_user, "manager": who.manager}


class AccountPatch(BaseModel):
    label: str | None = Field(None, max_length=120)
    shared: bool | None = None
    is_default: bool | None = None
    daily_limit: int | None = Field(None, ge=1, le=100)
    defaults: dict | None = None


@router.patch("/accounts/{aid}")
def patch_account(aid: int, body: AccountPatch, request: Request, db: Session = Depends(get_db, scope="function")):
    who = me(request)
    a = account(db, aid, who, manage=True)
    if body.label is not None:
        a.label = body.label.strip()
    if body.daily_limit:
        a.daily_limit = body.daily_limit
    if body.shared is not None:
        if a.owner != who.id and not (a.owner == "" and body.shared):
            raise HTTPException(403, "Only the person who connected this account can change sharing")
        a.shared = body.shared
    if body.is_default:
        for x in db.scalars(select(SocialAccount).where(SocialAccount.platform == a.platform, SocialAccount.owner == a.owner)).all():
            x.is_default = x.id == a.id
        if a.ig_id:
            from ..services.ig_integration import set_default

            set_default(db, a.ig_id)
    if body.defaults is not None:
        d = body.defaults
        clean = {"hashtags": ["#" + str(h).strip("# ").replace(" ", "")[:60] for h in d.get("hashtags") or [] if str(h).strip("# ")][:15], "queue_times": sorted({t for t in d.get("queue_times") or [] if _hhmm(t)})[:12]}
        if a.platform == "youtube":
            clean |= {"category": str(d["category"]) if str(d.get("category")) in platforms.YOUTUBE_CATEGORIES else "", "privacy": d.get("privacy") if d.get("privacy") in ("public", "unlisted", "private") else "public", "made_for_kids": d.get("made_for_kids") if d.get("made_for_kids") in (True, False) else None}
        if a.platform == "instagram":
            clean["share_to_feed"] = d.get("share_to_feed") is not False
        a.defaults = {k: v for k, v in clean.items() if v not in ("", None, [])}
    return ser_account(a, who)


def _hhmm(t) -> bool:
    try:
        return bool(datetime.strptime(str(t), "%H:%M"))
    except ValueError:
        return False


@router.post("/accounts/{aid}/refresh")
def refresh_account(aid: int, request: Request, db: Session = Depends(get_db, scope="function")):
    who = me(request)
    a = account(db, aid, who)
    if not a.active:
        raise HTTPException(409, "This account is disconnected")
    try:
        service.refresh(db, a)
    except SocialError as e:
        db.commit()  # keep what was learned about the account
        raise bad(e, 502) from e
    return ser_account(a, who)


@router.post("/accounts/{aid}/disconnect")
def disconnect(aid: int, request: Request, db: Session = Depends(get_db, scope="function")):
    who = me(request)
    a = account(db, aid, who, manage=True)
    if not a.active:
        raise HTTPException(409, "This account is already disconnected")
    message = service.disconnect(db, a, who)
    return {"account": ser_account(a, who), "message": message}


# ------------------------------------------------------------------ content to post
@router.get("/content")
def content(q: str = Query("", max_length=100), db: Session = Depends(get_db, scope="function")):
    """Finished work that can be posted: projects, approved reels, pictures and uploaded videos."""
    like = lambda col: col.icontains(q, autoescape=True)  # noqa: E731
    pq = select(StudioProject).where(StudioProject.render_id.is_not(None)).order_by(StudioProject.updated_at.desc()).limit(24)
    out = []
    for p in db.scalars(pq.where(like(StudioProject.title)) if q else pq).all():
        m = db.get(StudioMedia, p.render_id)
        if m:
            out.append({"source": {"type": "project", "id": p.id}, "title": p.title, "what": f"Video, {m.duration:.0f} s" if m.kind == "render" else f"{len(m.meta['slides'])} slides", "thumb": f"{studio_files.link(m.id)}&part=cover" if m.kind == "render" else studio_files.link(m.meta["slides"][0]), "at": iso(p.updated_at), "group": "projects"})
    rq = select(Reel).where(Reel.status.in_([ReelStatus.approved.value, ReelStatus.scheduled.value, ReelStatus.published.value])).order_by(Reel.updated_at.desc()).limit(24)
    for r in db.scalars(rq.where(like(Reel.title)) if q else rq).all():
        if not (r.render_meta or {}).get("studio_project") and current_approval(db, r):
            out.append({"source": {"type": "reel", "id": r.id}, "title": r.title, "what": f"Approved reel, {r.duration_s:.0f} s", "thumb": storage.studio_url(r.cover_key), "at": iso(r.updated_at), "group": "projects"})
    M = StudioMedia
    for group, cond in (("videos", (M.kind == "video") & (M.origin == "uploaded") & M.scene_id.is_(None)), ("images", (M.kind == "image") & M.origin.in_(["generated", "composed", "archive", "uploaded"]) & M.scene_id.is_(None))):
        mq = select(M).where(cond).order_by(M.id.desc()).limit(36)
        for m in db.scalars(mq.where(or_(like(M.name), like(M.prompt))) if q else mq).all():
            if m.meta.get("role") in ("logo", "narration"):
                continue
            cover = m.meta.get("cover_media") if m.kind == "video" else m.id
            out.append({"source": {"type": "media", "ids": [m.id]}, "media_id": m.id, "title": m.name or m.prompt[:80] or "Untitled", "what": f"Uploaded video, {m.duration:.0f} s" if m.kind == "video" else f"Picture, {m.width} x {m.height}", "thumb": studio_files.link(cover), "at": iso(m.created_at), "group": group})
    return {"items": out}


class UploadStart(BaseModel):
    name: str = Field(max_length=300)
    size: int
    rights: bool = False


@router.post("/uploads")
def upload_start(body: UploadStart, request: Request):
    if not body.rights:
        raise HTTPException(400, "Confirm that you own this video or may use it")
    try:
        return {"id": ingest.start(body.name, body.size, me(request).id), "piece": ingest.PIECE}
    except ingest.UploadProblem as e:
        raise bad(e, 400) from e


@router.put("/uploads/{uid}")
async def upload_piece(uid: str, request: Request, offset: int = Query(ge=0)):
    """Raw bytes. Answers with how much has arrived, so a broken connection continues instead of starting again."""
    if int(request.headers.get("content-length") or 0) > ingest.PIECE:
        raise HTTPException(413, "Send smaller pieces")
    try:
        return {"received": ingest.piece(uid, me(request).id, offset, await request.body())}
    except ingest.UploadProblem as e:
        raise bad(e, 400) from e


@router.post("/uploads/{uid}/finish")
def upload_finish(uid: str, request: Request):
    who = me(request)
    try:
        i = ingest.info(uid, who.id)
    except ingest.UploadProblem as e:
        raise bad(e, 400) from e
    if i["received"] != i["size"]:
        raise HTTPException(409, "The upload isn't complete")
    return {"job_id": enqueue("studio_social_upload", upload_id=uid, owner=who.id, user=who.name)}


@router.get("/jobs/{jid}")
def job(jid: int, db: Session = Depends(get_db, scope="function")):
    j = db.get(Job, jid)
    if j is None or not j.kind.startswith(("studio_social_", "social_stats")):
        raise HTTPException(404, "Job not found")
    out = ser_job(j)
    if out["message"].startswith("media:"):
        out |= {"media_id": int(out["message"][6:]), "message": "The video is ready"}
    return out


# ------------------------------------------------------------------ posts
class Source(BaseModel):
    type: Literal["project", "reel", "media"]
    id: int | None = None
    ids: list[int] = Field([], max_length=10)


class PublicationIn(BaseModel):
    source: Source
    title: str = Field("", max_length=200)
    text: str = Field("", max_length=20000)
    account_ids: list[int] = Field([], max_length=50)


@router.post("/publications")
def create(body: PublicationIn, request: Request, db: Session = Depends(get_db, scope="function")):
    who = me(request)
    try:
        p = service.create(db, body.source.model_dump(exclude_none=True), who, body.title.strip(), body.text)
        service.add_targets(db, p, [account(db, i, who) for i in body.account_ids])
    except service.Problem as e:
        raise bad(e, 400) from e
    return ser_publication(db, p, who)


@router.get("/publications")
def publications(request: Request, state: Literal["all", "drafts", "planned", "done"] = "all", page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100), db: Session = Depends(get_db, scope="function")):
    who = me(request)
    ids = account_ids(db, who)
    q = select(Publication).where(visible_publications(who, ids))
    sub = lambda *st: Publication.id.in_(select(PublicationTarget.publication_id).where(PublicationTarget.status.in_(st)))  # noqa: E731
    if state == "drafts":
        q = q.where(~sub(*engine.OPEN, "failed", "needs_reauth"))
    elif state == "planned":
        q = q.where(sub(*engine.MOVING, "needs_reauth"))
    elif state == "done":
        q = q.where(sub("published"))

    def row(p: Publication) -> dict:
        return {"id": p.id, "title": p.title, "kind": p.kind, "thumb": studio_files.link(p.cover_id or p.media[0]), "created_at": iso(p.created_at), "mine": p.owner == who.id, "targets": [{"id": t.id, "account": brief_account(t.account), "status": t.status, "permalink": t.permalink, "local": _local(t.published_at or t.scheduled_at, t.timezone)} for t in p.targets if p.owner == who.id or t.account_id in ids]}
    return page_of(db, q.order_by(Publication.id.desc()), page, page_size, row)


@router.get("/publications/{pid}")
def read_publication(pid: int, request: Request, db: Session = Depends(get_db, scope="function")):
    who = me(request)
    return ser_publication(db, publication(db, pid, who), who)


class PublicationPatch(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=200)
    text: str | None = Field(None, max_length=20000)
    cover_id: int | None = None
    ai_generated: bool | None = None


@router.patch("/publications/{pid}")
def patch_publication(pid: int, body: PublicationPatch, request: Request, db: Session = Depends(get_db, scope="function")):
    who = me(request)
    p = publication(db, pid, who, edit=True)
    if body.title:
        p.title = body.title.strip()
    if body.text is not None:
        p.text = body.text
    if body.cover_id is not None:
        m = db.get(StudioMedia, body.cover_id)
        if m is None or m.kind != "image":
            raise HTTPException(400, "Choose a picture")
        p.cover_id = m.id
    if body.ai_generated is not None:
        p.ai_generated = body.ai_generated
    db.flush()
    return ser_publication(db, p, who)


@router.delete("/publications/{pid}")
def delete_publication(pid: int, request: Request, db: Session = Depends(get_db, scope="function")):
    who = me(request)
    p = publication(db, pid, who, edit=True)
    if any(t.status in (*engine.OPEN, "needs_reauth") for t in p.targets):
        raise HTTPException(409, "Cancel its planned posts first. Posts that are already online stay in your history.")
    db.delete(p)
    return {"ok": True}


@router.post("/publications/{pid}/duplicate")
def duplicate(pid: int, request: Request, db: Session = Depends(get_db, scope="function")):
    who = me(request)
    p = publication(db, pid, who)
    ids = account_ids(db, who)
    n = Publication(owner=who.id, owner_name=who.name, title=f"{p.title} (copy)"[:200], kind=p.kind, source=p.source, media=p.media, cover_id=p.cover_id, text=p.text, fingerprint=p.fingerprint, ai_generated=p.ai_generated)
    db.add(n)
    for t in p.targets:
        if t.account_id in ids and t.account.active:
            n.targets.append(PublicationTarget(account=t.account, format=t.format, fields=t.fields, media_override=t.media_override, timezone=t.timezone, state={}, stats={}))
    db.flush()
    return ser_publication(db, n, who)


class AccountsIn(BaseModel):
    account_ids: list[int] = Field(max_length=50)


@router.put("/publications/{pid}/accounts")
def choose_accounts(pid: int, body: AccountsIn, request: Request, db: Session = Depends(get_db, scope="function")):
    """The full selection. Destinations that already started stay."""
    who = me(request)
    p = publication(db, pid, who, edit=True)
    rows = [account(db, i, who) for i in body.account_ids]
    for t in list(p.targets):
        if t.account_id not in body.account_ids and t.status in ("draft", "cancelled") and not t.published_at:
            p.targets.remove(t)
    db.flush()
    skipped = service.add_targets(db, p, rows)
    return {**ser_publication(db, p, who), "skipped": skipped}


class TextIn(BaseModel):
    target_ids: list[int] | None = None
    wish: str = Field("", max_length=1000)


@router.post("/publications/{pid}/write")
def write_texts(pid: int, body: TextIn, request: Request, db: Session = Depends(get_db, scope="function")):
    who = me(request)
    p = publication(db, pid, who, edit=True)
    if not ai.available():
        raise HTTPException(409, "Writing needs an AI provider for text. Add a key under Settings, AI providers and spending.")
    if not p.text.strip():
        raise HTTPException(409, "Say what this post is about first, so the AI doesn't have to guess")
    _free(db, p)
    db.commit()
    p.job_id = enqueue("studio_social_text", publication_id=pid, target_ids=body.target_ids, wish=body.wish, user=who.name)
    return {"job_id": p.job_id}


def _free(db: Session, p: Publication) -> None:
    j = db.get(Job, p.job_id) if p.job_id else None
    if j and j.status in ("queued", "running"):
        raise HTTPException(409, "This post is already being worked on. Wait for it to finish.")


class TargetPatch(BaseModel):
    format: str | None = None
    fields: dict | None = None
    use_original: bool = False


TEXT = {"caption": 70000, "title": 300, "description": 6000, "alt_text": 1000, "category": 4, "privacy": 10, "language": 10}


@router.patch("/targets/{tid}")
def patch_target(tid: int, body: TargetPatch, request: Request, db: Session = Depends(get_db, scope="function")):
    who = me(request)
    t = target(db, tid, who, edit=True)
    if t.status not in ("draft", "scheduled", "cancelled", "failed", "needs_reauth") or t.claimed_at or (t.status != "failed" and t.state):
        raise HTTPException(409, "This post has already started, so it can't be changed here")
    if body.format:
        if body.format not in service.next_formats(t.publication, t.account):
            raise HTTPException(400, f"{platforms.LABELS[t.account.platform]} can't post this content that way")
        t.format = body.format
    if body.use_original:
        t.media_override = None
    if body.fields is not None:
        f = dict(t.fields)
        for k, v in body.fields.items():
            if k in TEXT and isinstance(v, str):
                f[k] = v[:TEXT[k]]
            elif k in ("hashtags", "tags") and isinstance(v, list):
                f[k] = [("#" + str(x).strip("# ").replace(" ", "") if k == "hashtags" else str(x).strip("# "))[:100] for x in v if str(x).strip("# ")][:60]
            elif k in ("share_to_feed", "made_for_kids", "notify", "embeddable") and (isinstance(v, bool) or v is None):
                f[k] = v
            elif k == "cover_id" and (v is None or (isinstance(v, int) and (m := db.get(StudioMedia, v)) and m.kind == "image")):
                f[k] = v
        if {"caption", "title", "description"} & set(body.fields):
            f.pop("warnings", None)  # a person has read and changed the text
        t.fields = f
    db.flush()
    if t.status == "scheduled" and (e := service.review(db, t)["errors"]):
        raise HTTPException(409, f"This post is scheduled, so the change can't be saved: {e[0]}")
    return ser_target(db, t, who, True)


class FitIn(BaseModel):
    aspect: str


@router.post("/targets/{tid}/fit")
def fit_target(tid: int, body: FitIn, request: Request, db: Session = Depends(get_db, scope="function")):
    """A version in another shape, with nothing cropped or stretched."""
    who = me(request)
    t = target(db, tid, who, edit=True)
    if body.aspect not in ASPECTS or t.status not in ("draft", "cancelled", "failed"):
        raise HTTPException(400, "Unknown shape" if body.aspect not in ASPECTS else "Cancel the planned post first")
    _free(db, t.publication)
    db.commit()
    t.publication.job_id = enqueue("studio_social_fit", target_id=tid, aspect=body.aspect, user=who.name)
    return {"job_id": t.publication.job_id}


class PlanItem(BaseModel):
    target_id: int
    when: Literal["now", "at", "queue"]
    at: str = ""
    timezone: str = Field("", max_length=40)
    allow_duplicate: bool = False


class PlanIn(BaseModel):
    items: list[PlanItem] = Field(min_length=1, max_length=50)
    confirm: bool = False


@router.post("/publications/{pid}/confirm")
def confirm(pid: int, body: PlanIn, request: Request, db: Session = Depends(get_db, scope="function")):
    """The person has seen the summary. All chosen destinations are planned, or none."""
    if not body.confirm:
        raise HTTPException(400, "Look at the summary and confirm it")
    who = me(request)
    p = publication(db, pid, who, edit=True)
    own = {t.id: t for t in p.targets}
    p.confirmed_by, p.confirmed_at = who.name[:120], now()
    try:
        for i in body.items:
            t = own.get(i.target_id)
            if t is None:
                raise HTTPException(400, "Unknown destination")
            account(db, t.account_id, who)
            service.plan(db, t, i.when, i.at, i.timezone, i.allow_duplicate)
    except service.Problem as e:
        db.rollback()
        raise bad(e) from e
    audit(db, who.name, "social_confirmed", f"post {pid}", destinations=len(body.items))
    db.commit()
    for i in body.items:
        if i.when == "now":
            engine.claim(i.target_id)
    db.expire_all()
    return ser_publication(db, db.get(Publication, pid), who)


# ------------------------------------------------------------------ queue and calendar
def _items(db: Session, request: Request, conds: list, series_conds: list, limit: int = 400) -> list[dict]:
    who = me(request)
    ig = instagram_ids(db, request)
    ids = account_ids(db, who)
    q = select(PublicationTarget).join(Publication).where(or_(PublicationTarget.account_id.in_(ids), Publication.owner == who.id), *conds).order_by(PublicationTarget.scheduled_at).limit(limit)
    out = [ser_target(db, t, who) for t in db.scalars(q).all()]
    by = {a.ig_id: a for a in db.scalars(select(SocialAccount).where(SocialAccount.ig_id.in_(ig))).all()}
    out += [ser_series(db, j, by[j.account_id], who) for j in db.scalars(select(PublishJob).where(PublishJob.account_id.in_(ig), *series_conds).limit(limit)).all()]
    return sorted(out, key=lambda x: x["scheduled_at"] or "")


@router.get("/calendar")
def calendar(request: Request, start: str = Query(alias="from", pattern=r"^\d{4}-\d{2}-\d{2}$"), end: str = Query(alias="to", pattern=r"^\d{4}-\d{2}-\d{2}$"), db: Session = Depends(get_db, scope="function")):
    zone = ZoneInfo(get_settings().timezone)
    try:
        a = datetime.fromisoformat(start).replace(tzinfo=zone).astimezone(timezone.utc)
        b = datetime.fromisoformat(end).replace(tzinfo=zone).astimezone(timezone.utc) + timedelta(days=1)
    except ValueError as e:
        raise HTTPException(400, "Unknown date") from e
    if not timedelta(0) < b - a <= timedelta(days=62):
        raise HTTPException(400, "Choose up to two months")
    T = PublicationTarget
    return {"timezone": str(zone), "today": f"{datetime.now(zone):%Y-%m-%d}", "items": _items(db, request, [T.scheduled_at >= a, T.scheduled_at < b, T.status.notin_(["cancelled", "draft"])], [PublishJob.scheduled_at >= a, PublishJob.scheduled_at < b, PublishJob.status != "cancelled"])}


@router.get("/queue")
def queue(request: Request, db: Session = Depends(get_db, scope="function")):
    T, week = PublicationTarget, now() - timedelta(days=7)
    rows = _items(db, request, [or_(T.status.in_([*engine.MOVING, "needs_reauth"]), T.status.in_(["failed"]) & (T.scheduled_at >= now() - timedelta(days=30)), (T.status == "cancelled") & (T.scheduled_at >= week), (T.status == "published") & (T.published_at >= week))],
                  [or_(PublishJob.status.in_(["scheduled", "publishing", "retry_wait"]), (PublishJob.status.in_(["failed", "cancelled", "published"])) & (PublishJob.scheduled_at >= week))])
    return {"items": rows, "counts": {k: sum(r["status"] in v for r in rows) for k, v in {"planned": ("scheduled",), "working": ("queued", "uploading", "processing", "publishing"), "attention": ("failed", "needs_reauth"), "done": ("published",)}.items()}}


class RetimeIn(BaseModel):
    at: str
    timezone: str = Field("", max_length=40)


@router.post("/queue/{item}/reschedule")
def reschedule(item: str, body: RetimeIn, request: Request, db: Session = Depends(get_db, scope="function")):
    who = me(request)
    if item.startswith("p"):
        j = _series_job(db, item, request)
        if j.status != PublishStatus.scheduled.value:
            raise HTTPException(409, "Only a scheduled post can be moved")
        try:
            when = service.local_time(body.at, body.timezone or j.timezone)
        except service.Problem as e:
            raise bad(e, 400) from e
        j.scheduled_at = when
        j.history = [*j.history, {"t": now().isoformat(), "event": "rescheduled", "detail": body.at}]
        return {"ok": True}
    t = _item(db, item, who)
    if t.status not in ("scheduled", "queued") or t.claimed_at or t.state:
        raise HTTPException(409, "Only a post that hasn't started can be moved")
    try:
        service.plan(db, t, "at", body.at, body.timezone or t.timezone, allow_duplicate=True)
    except service.Problem as e:
        raise bad(e, 400) from e
    return ser_target(db, t, who)


def _series_job(db: Session, item: str, request: Request) -> PublishJob:
    j = db.get(PublishJob, int(item[1:])) if item[1:].isdigit() else None
    if j is None or j.account_id not in instagram_ids(db, request):
        raise HTTPException(404, "Post not found")
    return j


def _item(db: Session, item: str, who: Me) -> PublicationTarget:
    if not (item.startswith("t") and item[1:].isdigit()):
        raise HTTPException(404, "Post not found")
    return target(db, int(item[1:]), who, edit=True)


class RetryIn(BaseModel):
    checked: bool = False  # the person looked at the platform and it isn't there


@router.post("/queue/{item}/{action}")
def act(item: str, action: Literal["cancel", "retry", "publish-now"], request: Request, body: RetryIn | None = None, db: Session = Depends(get_db, scope="function")):
    who = me(request)
    if item.startswith("p"):
        from ..routers import publishing as old

        j = _series_job(db, item, request)
        if action == "cancel":
            old.cancel(j.id, request, db)
        elif action == "retry":
            old.retry(j.id, request, db)
        else:
            if j.status != PublishStatus.scheduled.value:
                raise HTTPException(409, "Only a scheduled post can be published now")
            j.scheduled_at = now()
            db.commit()
            scheduler.claim_due()
        return {"ok": True}
    t = _item(db, item, who)
    if t.claimed_at:
        raise HTTPException(409, "This post is being sent right now")
    if action == "cancel":
        if t.status not in (*engine.MOVING, "failed", "needs_reauth"):
            raise HTTPException(409, "There is nothing to cancel")
        if t.status in ("processing", "uploading") and t.account.platform != "instagram":
            raise HTTPException(409, f"{platforms.LABELS[t.account.platform]} already has it. Remove it there if you don't want it.")
        state = dict(t.state or {})
        engine.drop_public(state)
        t.state, t.status, t.next_attempt_at = {}, "cancelled", None
        engine.note(db, t, "cancelled", f"by {who.name}")
    elif action == "publish-now":
        if t.status != "scheduled":
            raise HTTPException(409, "Only a scheduled post can be published now")
        t.scheduled_at = t.next_attempt_at = now()
        t.status = "queued"
        engine.note(db, t, "publish_now", f"by {who.name}")
        db.commit()
        engine.claim(t.id)
        db.expire_all()
    else:
        if t.status not in ("failed", "needs_reauth", "queued"):
            raise HTTPException(409, "Only a failed post can be tried again")
        if (t.state or {}).get("unclear") and not (body and body.checked):
            raise HTTPException(409, f"This may already be on {platforms.LABELS[t.account.platform]}. Look there first, then confirm that it isn't.")
        if t.status == "needs_reauth" and (t.account.reauth_required or not t.account.active):
            raise HTTPException(409, "Connect the account again first")
        errors = service.review(db, t)["errors"]
        if errors:
            raise HTTPException(409, errors[0])
        if t.status == "failed":  # an upload that YouTube already holds goes on; anything else starts clean
            t.state = {k: v for k, v in (t.state or {}).items() if t.account.platform == "youtube" and k in ("video", "session", "sent")}
        t.attempts, t.last_error, t.status, t.next_attempt_at = 0, "", "queued", now()
        engine.note(db, t, "retried", f"by {who.name}")
        db.commit()
        engine.claim(t.id)
        db.expire_all()
    db.flush()
    return ser_target(db, db.get(PublicationTarget, t.id), who)


# ------------------------------------------------------------------ analytics and the AI manager
def _range(start: str | None, end: str | None, days: int) -> tuple[datetime, datetime | None]:
    if not start:
        return now() - timedelta(days=days), None
    zone = ZoneInfo(get_settings().timezone)
    try:
        a = datetime.fromisoformat(start).replace(tzinfo=zone)
        b = datetime.fromisoformat(end).replace(tzinfo=zone) + timedelta(days=1) if end else None
    except ValueError as e:
        raise HTTPException(400, "Unknown date") from e
    return a.astimezone(timezone.utc), b.astimezone(timezone.utc) if b else None


@router.get("/analytics")
def analytics(request: Request, days: int = Query(28, ge=1, le=365), start: str | None = Query(None, alias="from"), end: str | None = Query(None, alias="to"), platform: Platform | None = None, account_id: int | None = None, db: Session = Depends(get_db, scope="function")):
    who = me(request)
    instagram_ids(db, request)
    ids = {account(db, account_id, who).id} if account_id else account_ids(db, who)
    if platform:
        ids &= set(db.scalars(select(SocialAccount.id).where(SocialAccount.platform == platform)).all())
    return stats.overview(db, ids, *_range(start, end, days))


@router.post("/analytics/refresh")
def refresh_analytics(request: Request, account_id: int | None = None, db: Session = Depends(get_db, scope="function")):
    if account_id:
        account(db, account_id, me(request))
    if db.scalar(select(func.count(Job.id)).where(Job.kind == "social_stats", Job.status.in_(["queued", "running"]), Job.created_at >= now() - timedelta(minutes=30))):
        raise HTTPException(409, "The numbers are already being updated")
    enqueue("refresh_insights")
    return {"job_id": enqueue("social_stats", account_id=account_id)}


@router.get("/manager")
def manager_view(request: Request, db: Session = Depends(get_db, scope="function")):
    who = me(request)
    instagram_ids(db, request)
    reports = db.scalars(select(SocialReport).where(SocialReport.owner == who.id).order_by(SocialReport.week.desc()).limit(8)).all()
    return {**manager.findings(db, account_ids(db, who)), "reports": [{"id": r.id, "week": r.week, **r.data} for r in reports], "ai": ai.available()}


@router.post("/manager/advice")
def manager_advice(request: Request, db: Session = Depends(get_db, scope="function")):
    try:
        return manager.advise(db, me(request))
    except (ai.AIError, usage.BudgetReached) as e:
        raise bad(e) from e


@router.post("/manager/report")
def make_report(request: Request, db: Session = Depends(get_db, scope="function")):
    """The last seven days, now."""
    who = me(request)
    local = now().astimezone(ZoneInfo(get_settings().timezone))
    return manager.report(db, account_ids(db, who), (local - timedelta(days=6)).replace(hour=0, minute=0, second=0, microsecond=0))


@router.get("/notices")
def notices(request: Request, db: Session = Depends(get_db, scope="function")):
    who = me(request)
    owners = [who.id, *([""] if who.manager else [])]
    rows = db.scalars(select(SocialNotice).where(SocialNotice.owner.in_(owners), SocialNotice.read.is_(False)).order_by(SocialNotice.id.desc()).limit(20)).all()
    return [{"id": n.id, "tone": n.tone, "text": n.text, "link": n.link, "at": iso(n.at)} for n in rows]


@router.post("/notices/{nid}/read")
def read_notice(nid: int, request: Request, db: Session = Depends(get_db, scope="function")):
    n, who = db.get(SocialNotice, nid), me(request)
    if n is None or not (n.owner == who.id or (n.owner == "" and who.manager)):
        raise HTTPException(404, "Not found")
    n.read = True
    return {"ok": True}
