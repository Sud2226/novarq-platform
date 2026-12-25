from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import storage
from ..db import get_db
from ..jobs import enqueue
from ..models import Approval, Asset, Episode, Fact, PublishJob, PublishStatus, Reel, ReelStatus
from ..serializers import iso, publish_job as ser_pj, reel as ser
from ..services import scheduler
from ..services.approvals import ApprovalRequired, current_approval
from ..services.pipeline import STAGES
from ..services.scriptwriter import validate

router = APIRouter(prefix="/api", tags=["reels"])


@router.get("/reels")
def list_reels(status: str | None = None, db: Session = Depends(get_db, scope="function")):
    q = select(Reel).order_by(Reel.updated_at.desc())
    if status:
        q = q.where(Reel.status.in_(status.split(",")))
    return [ser(r) for r in db.scalars(q).all()]


@router.get("/reels/{reel_id}")
def get_reel(reel_id: int, db: Session = Depends(get_db, scope="function")):
    r = db.get(Reel, reel_id) or _404()
    out = ser(r, full=True)
    out["facts"] = [{"id": f.id, "year": f.year, "title": f.title, "claim": f.claim, "scope": f.scope, "sources": f.sources}
                    for f in db.scalars(select(Fact).where(Fact.id.in_(r.fact_ids or []))).all()]
    out["publish_jobs"] = [ser_pj(p) for p in db.scalars(select(PublishJob).where(PublishJob.reel_id == r.id).order_by(PublishJob.id.desc())).all()]
    out["approved_current"] = current_approval(db, r) is not None
    return out


def _revoke_if_approved(db: Session, r: Reel, reason: str) -> None:
    if r.status in (ReelStatus.approved.value, ReelStatus.scheduled.value):
        r.approvals.append(Approval(decision="revoked", note=reason, decided_by="system", video_key=r.video_key))
        for pj in db.scalars(select(PublishJob).where(PublishJob.reel_id == r.id, PublishJob.status.in_(
                [PublishStatus.scheduled.value, PublishStatus.retry_wait.value]))):
            pj.status = PublishStatus.cancelled.value
            pj.history = [*pj.history, {"t": datetime.now(timezone.utc).isoformat(), "event": "cancelled", "detail": reason}]
        r.status = ReelStatus.pending_approval.value


class ReelPatch(BaseModel):
    caption: str | None = None
    hashtags: list[str] | None = None
    music_asset_id: int | None = None


@router.patch("/reels/{reel_id}")
def patch_reel(reel_id: int, body: ReelPatch, db: Session = Depends(get_db, scope="function")):
    r = db.get(Reel, reel_id) or _404()
    data = body.model_dump(exclude_unset=True)
    if r.status == ReelStatus.published.value:
        raise HTTPException(409, "Published reels can't be edited here")
    if "caption" in data or "hashtags" in data:
        tags = data.get("hashtags", r.hashtags) or []
        if len(tags) > 30:
            raise HTTPException(400, "Instagram allows at most 30 hashtags")
        if len((data.get("caption", r.caption) or "")) + len(" ".join(tags)) > 2200:
            raise HTTPException(400, "Caption + hashtags exceed Instagram's 2,200 character limit")
        _revoke_if_approved(db, r, "Caption or hashtags edited after approval")
    if "music_asset_id" in data and data["music_asset_id"] is not None:
        a = db.get(Asset, data["music_asset_id"])
        if a is None or a.kind != "music":
            raise HTTPException(400, "Unknown music asset")
    for k, v in data.items():
        setattr(r, k, v)
    return ser(r, full=True)


class SceneEdit(BaseModel):
    narration: str
    on_screen_text: str = ""
    kicker: str = ""


class ScriptPatch(BaseModel):
    scenes: list[SceneEdit]


@router.put("/reels/{reel_id}/script")
def edit_script(reel_id: int, body: ScriptPatch, db: Session = Depends(get_db, scope="function")):
    r = db.get(Reel, reel_id) or _404()
    if r.status in (ReelStatus.generating.value, ReelStatus.published.value):
        raise HTTPException(409, f"Can't edit while {r.status}")
    script = dict(r.script)
    if len(body.scenes) != len(script.get("scenes", [])):
        raise HTTPException(400, "Scene count must stay the same")
    scenes = []
    for old, new in zip(script["scenes"], body.scenes):
        scenes.append({**old, "narration": new.narration.strip(), "on_screen_text": new.on_screen_text.strip(),
                       **({"kicker": new.kicker.strip()} if old.get("beat") == "nostalgia" else {})})
    script["scenes"], script["engine"] = scenes, f"{script.get('engine', '')}+edited"
    facts = db.scalars(select(Fact).where(Fact.id.in_(r.fact_ids or []))).all()
    errors = validate(script, facts, previous=None)
    if errors:
        raise HTTPException(422, {"errors": errors})
    r.script = script
    stages = dict(r.stages or {})
    stages["script"] = {**stages.get("script", {}), "edited_at": iso(datetime.now(timezone.utc))}
    r.stages = stages
    return ser(r, full=True)


class RunIn(BaseModel):
    from_stage: str = "script"


@router.post("/reels/{reel_id}/run")
def run(reel_id: int, body: RunIn, db: Session = Depends(get_db, scope="function")):
    r = db.get(Reel, reel_id) or _404()
    if body.from_stage not in STAGES:
        raise HTTPException(400, f"from_stage must be one of {STAGES}")
    if r.status == ReelStatus.generating.value:
        raise HTTPException(409, "Already generating")
    if r.status == ReelStatus.published.value:
        raise HTTPException(409, "Already published; generate a new reel for the episode instead")
    if (r.render_meta or {}).get("studio_project"):
        raise HTTPException(409, "This video was made in the studio. Change it in its project, then send it for approval again.")
    if body.from_stage != "script" and not r.script:
        raise HTTPException(400, "No script yet; run from 'script'")
    _revoke_if_approved(db, r, f"Re-run from stage '{body.from_stage}' (new render)")
    r.status = ReelStatus.generating.value
    db.commit()
    return {"job_id": enqueue("generate_reel", reel_id=r.id, from_stage=body.from_stage)}


class DecisionIn(BaseModel):
    note: str = ""
    editor: str = "editor"


@router.post("/reels/{reel_id}/approve")
def approve(reel_id: int, body: DecisionIn, db: Session = Depends(get_db, scope="function")):
    r = db.get(Reel, reel_id) or _404()
    if r.status not in (ReelStatus.pending_approval.value, ReelStatus.rejected.value):
        raise HTTPException(409, f"Only rendered reels awaiting review can be approved (status is {r.status})")
    if not r.video_key or not storage.exists(r.video_key):
        raise HTTPException(409, "No rendered video to approve")
    checks = (r.render_meta or {}).get("spec_check", {})
    if checks and not all(checks.values()):
        raise HTTPException(409, f"Render fails Instagram spec checks: {[k for k, v in checks.items() if not v]}")
    r.approvals.append(Approval(decision="approved", note=body.note, decided_by=body.editor, video_key=r.video_key))
    r.status = ReelStatus.approved.value
    db.flush()
    return ser(r, full=True)


@router.post("/reels/{reel_id}/reject")
def reject(reel_id: int, body: DecisionIn, db: Session = Depends(get_db, scope="function")):
    r = db.get(Reel, reel_id) or _404()
    if r.status == ReelStatus.published.value:
        raise HTTPException(409, "Already published")
    _revoke_if_approved(db, r, "Rejected by editor")
    r.approvals.append(Approval(decision="rejected", note=body.note, decided_by=body.editor, video_key=r.video_key))
    r.status = ReelStatus.rejected.value
    return ser(r, full=True)


class ScheduleIn(BaseModel):
    account_id: int | None = None  # None = the default publishing account
    date: str  # YYYY-MM-DD, in timezone
    time: str  # HH:MM
    timezone: str | None = None


@router.post("/reels/{reel_id}/schedule")
def schedule(reel_id: int, body: ScheduleIn, request: Request, db: Session = Depends(get_db, scope="function")):
    r = db.get(Reel, reel_id) or _404()
    account_id = _account(db, body.account_id, request)
    try:
        local = datetime.strptime(f"{body.date} {body.time}", "%Y-%m-%d %H:%M")
        pj = scheduler.schedule_reel(db, r, account_id, local, body.timezone)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except ApprovalRequired as e:
        raise HTTPException(409, str(e)) from e
    return ser_pj(pj, r)


def _account(db: Session, account_id: int | None, request: Request) -> int | None:
    """Only accounts this person may use, also when the default is meant."""
    from ..services.ig_integration import default_account
    from ..social import access

    if account_id is None:
        d = default_account(db)
        if d is None or d.id not in access.instagram_ids(db, request):
            return None if d is None else min(access.instagram_ids(db, request), default=-1)
        return d.id
    return access.instagram(db, account_id, request).id


class PublishNowIn(BaseModel):
    account_id: int | None = None  # None = the default publishing account
    confirm: bool = False


@router.post("/reels/{reel_id}/publish-now")
def publish_now(reel_id: int, body: PublishNowIn, request: Request, db: Session = Depends(get_db, scope="function")):
    if not body.confirm:
        raise HTTPException(400, "Publishing is irreversible: resend with confirm=true after previewing the reel")
    r = db.get(Reel, reel_id) or _404()
    pol = scheduler.policy(db)
    from zoneinfo import ZoneInfo

    now_local = datetime.now(ZoneInfo(pol.timezone)).replace(tzinfo=None, second=0, microsecond=0)
    try:
        pj = scheduler.schedule_reel(db, r, _account(db, body.account_id, request), now_local, pol.timezone, allow_now=True)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except ApprovalRequired as e:
        raise HTTPException(409, str(e)) from e
    pj.status, pj.next_attempt_at = PublishStatus.publishing.value, datetime.now(timezone.utc)
    db.commit()
    job_id = enqueue("publish", reel_id=r.id, publish_job_id=pj.id)
    return {"publish_job": ser_pj(pj, r), "job_id": job_id}


# ------------------------------------------------------------------ assets (licensed music)
@router.get("/assets")
def list_assets(kind: str | None = None, db: Session = Depends(get_db, scope="function")):
    q = select(Asset).order_by(Asset.id.desc()).limit(200)
    if kind:
        q = q.where(Asset.kind == kind)
    return [{"id": a.id, "kind": a.kind, "label": a.label, "license": a.license, "url": storage.studio_url(a.key),
             "reel_id": a.reel_id, "created_at": iso(a.created_at)} for a in db.scalars(q).all()]


@router.post("/assets/music")
async def upload_music(file: UploadFile = File(...), label: str = Form(...), license: str = Form(...),
                       db: Session = Depends(get_db, scope="function")):
    if len(license.strip()) < 10:
        raise HTTPException(400, "Describe the licence (source, licence type, proof/URL). Unlicensed music can't be used.")
    ext = (file.filename or "track.mp3").rsplit(".", 1)[-1].lower()
    if ext not in ("mp3", "wav", "m4a", "aac", "ogg", "flac"):
        raise HTTPException(400, "Unsupported audio format")
    a = Asset(kind="music", key="", label=label, license=license)
    db.add(a)
    db.flush()
    a.key = f"music/{a.id}.{ext}"
    storage.local_path(a.key).write_bytes(await file.read())
    storage.put(a.key)
    return {"id": a.id, "label": a.label, "url": storage.studio_url(a.key)}


def _404():
    raise HTTPException(404, "Not found")
