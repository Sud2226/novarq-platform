"""Research schedules, driven by the studio's existing one-minute tick."""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import session_scope
from ..models import Job
from .models import ResearchSchedule
from .util import now, utc

# Limits stop a typing mistake from hammering a source.
DEFAULTS = {"signals": ("Refresh fast-moving signals", 60, 30), "rankings": ("Check news coverage and update rankings", 360, 60),
            "ideas": ("Write content recommendations", 720, 180), "daily": ("Daily opportunity report", 1440, 720), "weekly": ("Weekly performance review", 10080, 1440)}


def ensure(db: Session) -> list[ResearchSchedule]:
    rows = {r.key: r for r in db.scalars(select(ResearchSchedule)).all()}
    for i, (key, (label, every, _)) in enumerate(DEFAULTS.items()):
        if key not in rows:
            rows[key] = ResearchSchedule(key=key, label=label, interval_minutes=every, next_run_at=now() + timedelta(minutes=2 + 6 * i))
            db.add(rows[key])
    db.flush()
    return [rows[k] for k in DEFAULTS]


def busy(db: Session) -> bool:
    return db.scalar(select(Job.id).where(Job.kind == "trends_research", Job.status.in_(["queued", "running"])).limit(1)) is not None


def run_due(at: datetime | None = None) -> str | None:
    """Start at most one research job at a time, so research can't pile up."""
    from ..jobs import enqueue

    if not get_settings().trends_enabled:
        return None
    at = at or now()
    with session_scope() as db:
        rows = ensure(db)
        if busy(db):
            return None
        due = [r for r in rows if r.enabled and r.next_run_at and utc(r.next_run_at) <= at]
        if not due:
            return None
        r = min(due, key=lambda x: utc(x.next_run_at))
        r.next_run_at, r.last_run_at, r.last_status, r.last_message = at + timedelta(minutes=r.interval_minutes), at, "running", ""
        key = r.key
    enqueue("trends_research", schedule=key)
    return key
