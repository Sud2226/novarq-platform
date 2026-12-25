"""Scheduling: claim due jobs, schedule approved reels, fill weekly slots (opt-in), refresh tokens/insights."""
from __future__ import annotations

import logging
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ..db import session_scope
from ..jobs import enqueue
from ..models import (Episode, InstagramAccount, MediaInsight, PublishingPolicy, PublishJob, PublishStatus, Reel,
                      ReelStatus, ScheduleSlot)
from .approvals import require_approval


log = logging.getLogger("tm.scheduler")
LONG_JOBS = {"studio_render": 300, "studio_media": 240, "studio_story": 120, "studio_brief": 300, "studio_social_upload": 200, "studio_social_fit": 200}  # minutes; long videos take hours


class ScheduleError(ValueError):
    pass


def _utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def policy(db: Session) -> PublishingPolicy:
    p = db.get(PublishingPolicy, 1)
    if p is None:
        p = PublishingPolicy(id=1)
        db.add(p)
        db.flush()
    return p


def schedule_reel(db: Session, reel: Reel, account_id: int | None, local_dt: datetime, tz: str | None = None,
                  now: datetime | None = None, allow_now: bool = False) -> PublishJob:
    """local_dt is a naive wall-clock time in `tz` (default policy timezone, Asia/Kolkata)."""
    pol = policy(db)
    zone = ZoneInfo(tz or pol.timezone)
    now = now or datetime.now(timezone.utc)
    appr = require_approval(db, reel)
    account_id = account_id or _default_account_id(db)
    acct = db.get(InstagramAccount, account_id) if account_id else None
    if acct is None or not acct.active:
        raise ScheduleError("Choose a connected Instagram account (or set a default in Settings → Integrations → Instagram).")
    when = (local_dt if local_dt.tzinfo else local_dt.replace(tzinfo=zone)).astimezone(timezone.utc)
    if not allow_now and when < now + timedelta(minutes=2):
        raise ScheduleError("Pick a time at least 2 minutes in the future (or use Publish now).")
    day_local = when.astimezone(zone).date()
    day_start = datetime.combine(day_local, time.min, zone).astimezone(timezone.utc)
    same_day = db.scalar(select(func.count(PublishJob.id)).where(
        PublishJob.account_id == account_id, PublishJob.scheduled_at >= day_start, PublishJob.scheduled_at < day_start + timedelta(days=1),
        PublishJob.status.in_([PublishStatus.scheduled.value, PublishStatus.publishing.value, PublishStatus.retry_wait.value, PublishStatus.published.value])))
    if same_day >= pol.max_posts_per_day:
        raise ScheduleError(f"{day_local} already has {same_day} post(s); your limit is {pol.max_posts_per_day} per day.")
    existing = db.scalar(select(PublishJob).where(PublishJob.reel_id == reel.id, PublishJob.status.in_(
        [PublishStatus.scheduled.value, PublishStatus.retry_wait.value, PublishStatus.publishing.value])))
    if existing:
        raise ScheduleError(f"This reel is already queued (job #{existing.id}). Cancel it first to reschedule.")
    pj = PublishJob(reel_id=reel.id, account_id=account_id, approval_id=appr.id, scheduled_at=when, timezone=str(zone),
                    history=[{"t": now.isoformat(), "event": "scheduled", "detail": f"{local_dt:%Y-%m-%d %H:%M} {zone}"}])
    db.add(pj)
    reel.status = ReelStatus.scheduled.value
    db.flush()
    return pj


def claim_due(now: datetime | None = None) -> list[int]:
    now = now or datetime.now(timezone.utc)
    claimed = []
    with session_scope() as s:
        due = s.scalars(select(PublishJob).where(
            ((PublishJob.status == PublishStatus.scheduled.value) & (PublishJob.scheduled_at <= now)) |
            ((PublishJob.status == PublishStatus.retry_wait.value) & (PublishJob.next_attempt_at <= now)))).all()
        for pj in due:
            res = s.execute(update(PublishJob).where(PublishJob.id == pj.id, PublishJob.status == pj.status)
                            .values(status=PublishStatus.publishing.value, next_attempt_at=now))
            if res.rowcount == 1:
                claimed.append((pj.id, pj.reel_id))
    for pj_id, reel_id in claimed:
        enqueue("publish", reel_id=reel_id, publish_job_id=pj_id)
    return [c[0] for c in claimed]


def recover_stale(now: datetime | None = None, minutes: int = 45) -> int:
    """A worker crash can leave a job 'publishing' forever; put it back in the retry queue."""
    now = now or datetime.now(timezone.utc)
    with session_scope() as s:
        res = s.execute(update(PublishJob).where(PublishJob.status == PublishStatus.publishing.value,
                                                 PublishJob.next_attempt_at < now - timedelta(minutes=minutes))
                        .values(status=PublishStatus.retry_wait.value, next_attempt_at=now))
        return res.rowcount


def recover_jobs(now: datetime | None = None) -> dict:
    """Self-healing for lost queue messages and crashed workers (e.g. a restart during a deploy).
    - jobs still 'queued' after 10 min are dispatched again (run_job only starts a job once);
    - render jobs 'running' for over 45 min are marked failed so the reel can be re-run."""
    from ..jobs import dispatch
    from ..models import Job

    now = now or datetime.now(timezone.utc)
    redispatch, failed = [], 0
    with session_scope() as s:
        for job in s.scalars(select(Job).where(Job.status == "queued")).all():
            if now - _utc(job.created_at) > timedelta(minutes=10):
                redispatch.append(job.id)
        for job in s.scalars(select(Job).where(Job.status == "running", (Job.kind == "generate_reel") | (Job.kind == "social_stats") | Job.kind.like("trends_%") | Job.kind.like("studio_%"))).all():
            if now - _utc(job.created_at) > timedelta(minutes=LONG_JOBS.get(job.kind, 45)):
                job.status, job.error = "failed", "Worker stopped before finishing (recovered by scheduler)."
                job.finished_at = now
                reel = s.get(Reel, job.reel_id) if job.reel_id else None
                if reel and reel.status == ReelStatus.generating.value:
                    reel.status, reel.error = ReelStatus.failed.value, "Render interrupted (worker restarted). Re-run it."
                failed += 1
    for job_id in redispatch:
        dispatch(job_id)
    return {"redispatched": redispatch, "interrupted": failed}


def upcoming_slots(db: Session, days: int = 7, now: datetime | None = None) -> list[dict]:
    pol = policy(db)
    zone = ZoneInfo(pol.timezone)
    now = now or datetime.now(timezone.utc)
    today = now.astimezone(zone).date()
    out = []
    for slot in db.scalars(select(ScheduleSlot).where(ScheduleSlot.enabled.is_(True))).all():
        hh, mm = map(int, slot.time_local.split(":"))
        for d in range(days):
            day = today + timedelta(days=d)
            if day.weekday() != slot.weekday:
                continue
            at = datetime.combine(day, time(hh, mm), zone)
            if at.astimezone(timezone.utc) > now:
                out.append({"slot": slot, "local": at})
    return sorted(out, key=lambda x: x["local"])


def _default_account_id(db: Session) -> int | None:
    from .ig_integration import default_account

    a = default_account(db)
    return a.id if a else None


def fill_slots(now: datetime | None = None) -> list[int]:
    """Opt-in: place approved, unscheduled reels into upcoming weekly slots. Never approves anything itself."""
    made = []
    with session_scope() as s:
        if not policy(s).auto_fill_slots:
            return []
        for item in upcoming_slots(s, now=now):
            slot, local = item["slot"], item["local"]
            account_id = slot.account_id or _default_account_id(s)
            if not account_id:
                continue
            at_utc = local.astimezone(timezone.utc)
            clash = s.scalar(select(PublishJob).where(PublishJob.account_id == account_id,
                                                      PublishJob.scheduled_at.between(at_utc - timedelta(minutes=30), at_utc + timedelta(minutes=30)),
                                                      PublishJob.status != PublishStatus.cancelled.value))
            if clash:
                continue
            q = select(Reel).join(Episode).where(Reel.status == ReelStatus.approved.value).order_by(Reel.updated_at)
            if slot.series_id:
                q = q.where(Episode.series_id == slot.series_id)
            reel = s.scalars(q).first()
            if reel is None:
                continue
            try:
                pj = schedule_reel(s, reel, account_id, local.replace(tzinfo=None), str(local.tzinfo), now=now)
                pj.history = [*pj.history, {"t": (now or datetime.now(timezone.utc)).isoformat(), "event": "auto_slot", "detail": f"slot {slot.id}"}]
                made.append(pj.id)
            except Exception:  # noqa: BLE001 — a full day or other rule simply skips this slot
                continue
    return made


def refresh_tokens(now: datetime | None = None) -> int:
    from ..security import decrypt_token, encrypt_token
    from . import instagram as ig

    now = now or datetime.now(timezone.utc)
    n = 0
    with session_scope() as s:
        for acct in s.scalars(select(InstagramAccount).where(InstagramAccount.active.is_(True),
                                                             InstagramAccount.reauth_required.is_(False))).all():
            exp = _utc(acct.token_expires_at) if acct.token_expires_at else None
            if exp and exp <= now:
                continue  # expired tokens can't be refreshed: Settings shows "Token expired"
            last = _utc(acct.token_refreshed_at) if acct.token_refreshed_at else _utc(acct.connected_at)
            if exp and exp - now < timedelta(days=10) and now - last > timedelta(days=1):
                try:
                    with ig.http_client() as c:
                        fresh = ig.refresh_long_lived(decrypt_token(acct.access_token_enc), c)
                except ig.IGError as e:
                    if ig.is_token_error(e):
                        acct.reauth_required, acct.last_error = True, str(e)[:500]
                    continue
                acct.access_token_enc = encrypt_token(fresh["access_token"])
                acct.token_expires_at, acct.token_refreshed_at = fresh["expires_at"], now
                n += 1
    return n


def tick(now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    out = {"recovered": recover_stale(now), "jobs": recover_jobs(now), "filled": fill_slots(now), "claimed": claim_due(now)}
    try:
        out["tokens_refreshed"] = refresh_tokens(now)
    except Exception as e:  # noqa: BLE001
        out["tokens_error"] = str(e)
    with session_scope() as s:
        published = s.scalar(select(func.count(PublishJob.id)).where(PublishJob.status == PublishStatus.published.value))
        last = s.scalar(select(func.max(MediaInsight.fetched_at)))
    if published and (last is None or now - _utc(last) > timedelta(hours=6)):
        enqueue("refresh_insights")
        out["insights"] = "queued"
    try:
        from ..social.engine import tick as social_tick

        out["social"] = social_tick(now)
    except Exception as e:  # noqa: BLE001
        log.exception("social publishing tick failed")
        out["social_error"] = str(e)
    try:  # trend research must never hold up publishing
        from ..trends.schedules import run_due

        out["trends"] = run_due(now)
    except Exception as e:  # noqa: BLE001
        out["trends_error"] = str(e)
    return out


def local_day(d: date, tz: str) -> tuple[datetime, datetime]:
    z = ZoneInfo(tz)
    a = datetime.combine(d, time.min, z)
    return a.astimezone(timezone.utc), (a + timedelta(days=1)).astimezone(timezone.utc)
