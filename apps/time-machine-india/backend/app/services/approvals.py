"""Approval rules shared by the API, scheduler and publisher."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Approval, Reel, ReelStatus


class ApprovalRequired(RuntimeError):
    pass


def current_approval(db: Session, reel: Reel) -> Approval | None:
    """The approval that covers the reel's *current* render, if any (a later revoke/reject voids it)."""
    last = db.scalar(select(Approval).where(Approval.reel_id == reel.id).order_by(Approval.id.desc()).limit(1))
    if last and last.decision == "approved" and last.video_key == reel.video_key and reel.video_key:
        return last
    return None


def require_approval(db: Session, reel: Reel) -> Approval:
    appr = current_approval(db, reel)
    if appr is None or reel.status not in (ReelStatus.approved.value, ReelStatus.scheduled.value, ReelStatus.published.value):
        raise ApprovalRequired("This exact render has not been approved. Preview and approve it before scheduling or publishing.")
    return appr
