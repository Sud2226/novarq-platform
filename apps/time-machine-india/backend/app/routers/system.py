from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import provider_status
from ..db import get_db
from ..models import Fact, Job, PublishJob, PublishStatus, Reel, ReelStatus
from ..services import insights
from ..services.scheduler import policy as get_policy

router = APIRouter(prefix="/api", tags=["system"])
CONFIRM_TEXT = "I approve automatic publishing"


@router.get("/system/providers")
def providers(db: Session = Depends(get_db, scope="function")):
    from ..services.ig_integration import overall_status
    from ..services.ig_config import resolve

    out = provider_status()
    cfg = resolve(db)
    st = overall_status(db, cfg)
    out["instagram"] = {"configured": cfg.ready, "source": cfg.source, "status": st["status"], "label": st["label"],
                        "api_version": cfg.api_version, "redirect_uri": cfg.redirect_uri, "scopes": cfg.scopes}
    out["warnings"] = [w for w in out["warnings"] if not w.startswith("APP_SECRET_KEY")] + (
        [] if cfg.encryption_ready else ["APP_SECRET_KEY is empty: Instagram tokens and the Meta app secret cannot be stored."])
    return out


class PolicyIn(BaseModel):
    mode: str | None = None
    auto_fill_slots: bool | None = None
    max_posts_per_day: int | None = None
    timezone: str | None = None
    mark_ai_generated: bool | None = None
    share_to_feed: bool | None = None
    confirm_text: str | None = None


def _policy_out(p) -> dict:
    return {"mode": p.mode, "auto_fill_slots": p.auto_fill_slots, "max_posts_per_day": p.max_posts_per_day,
            "timezone": p.timezone, "mark_ai_generated": p.mark_ai_generated, "share_to_feed": p.share_to_feed,
            "policy_confirmed_at": p.policy_confirmed_at.isoformat() if p.policy_confirmed_at else None,
            "confirm_text_required": CONFIRM_TEXT}


@router.get("/system/policy")
def read_policy(db: Session = Depends(get_db, scope="function")):
    return _policy_out(get_policy(db))


@router.put("/system/policy")
def update_policy(body: PolicyIn, db: Session = Depends(get_db, scope="function")):
    p = get_policy(db)
    if body.mode is not None:
        if body.mode not in ("approve_each", "auto_approve"):
            raise HTTPException(400, "mode must be approve_each or auto_approve")
        if body.mode == "auto_approve" and p.mode != "auto_approve":
            if (body.confirm_text or "").strip() != CONFIRM_TEXT:
                raise HTTPException(400, f"To enable automatic approval, type exactly: {CONFIRM_TEXT}")
            p.policy_confirmed_at, p.policy_confirmed_text = datetime.now(timezone.utc), CONFIRM_TEXT
        if body.mode == "approve_each":
            p.policy_confirmed_at = None
        p.mode = body.mode
    if body.auto_fill_slots is not None:
        p.auto_fill_slots = body.auto_fill_slots
    if body.max_posts_per_day is not None:
        if not 1 <= body.max_posts_per_day <= 25:
            raise HTTPException(400, "max_posts_per_day must be 1-25")
        p.max_posts_per_day = body.max_posts_per_day
    if body.timezone:
        from zoneinfo import ZoneInfo

        ZoneInfo(body.timezone)
        p.timezone = body.timezone
    if body.mark_ai_generated is not None:
        p.mark_ai_generated = body.mark_ai_generated
    if body.share_to_feed is not None:
        p.share_to_feed = body.share_to_feed
    return _policy_out(p)


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db, scope="function")):
    def count_reels(*statuses):
        return db.scalar(select(func.count(Reel.id)).where(Reel.status.in_(statuses)))
    total = db.scalar(select(func.count(Reel.id))) or 0
    perf = insights.summary(db)
    recent = db.scalars(select(Reel).order_by(Reel.updated_at.desc()).limit(6)).all()
    from ..serializers import reel as ser_reel
    return {
        "kpis": {
            "total_reels": total,
            "pending_approvals": count_reels(ReelStatus.pending_approval.value),
            "scheduled": db.scalar(select(func.count(PublishJob.id)).where(PublishJob.status.in_([PublishStatus.scheduled.value, PublishStatus.retry_wait.value]))),
            "published": db.scalar(select(func.count(PublishJob.id)).where(PublishJob.status == PublishStatus.published.value)),
            "failed_publishing": db.scalar(select(func.count(PublishJob.id)).where(PublishJob.status == PublishStatus.failed.value)),
            "generating": count_reels(ReelStatus.generating.value),
            "verified_facts": db.scalar(select(func.count(Fact.id)).where(Fact.status == "verified")),
            "candidate_facts": db.scalar(select(func.count(Fact.id)).where(Fact.status.in_(["candidate", "source_checked"]))),
        },
        "performance": {k: perf[k] for k in ("totals", "engagement_rate_pct", "follower_growth", "followers", "has_data")},
        "recent_reels": [ser_reel(r) for r in recent],
    }


@router.get("/jobs")
def jobs(reel_id: int | None = None, limit: int = 30, db: Session = Depends(get_db, scope="function")):
    q = select(Job).order_by(Job.id.desc()).limit(limit)
    if reel_id:
        q = q.where(Job.reel_id == reel_id)
    return [{"id": j.id, "kind": j.kind, "reel_id": j.reel_id, "status": j.status, "log": j.log[-30:], "error": j.error,
             "created_at": j.created_at.isoformat(), "finished_at": j.finished_at.isoformat() if j.finished_at else None}
            for j in db.scalars(q).all()]
