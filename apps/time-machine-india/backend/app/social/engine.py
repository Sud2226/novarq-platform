"""Publishing engine. Each destination moves on its own in small steps, so one that fails or is slow never holds up the others.

draft -> scheduled/queued -> uploading/processing -> published | failed | needs_reauth | cancelled
"""
from __future__ import annotations

import logging
import secrets
import shutil
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from .. import storage
from ..config import get_settings
from ..db import session_scope
from ..jobs import enqueue
from ..models import PublishJob
from ..studio.models import StudioMedia
from ..trends.util import now, utc
from .adapters import ADAPTERS, SocialError
from .adapters.base import Media, Post
from .models import PublicationLog, PublicationTarget, SocialAccount, SocialNotice
from .platforms import DAY_CAP, LABELS

log = logging.getLogger("tm.social")
MOVING = ("scheduled", "queued", "uploading", "processing")  # the engine will act on these
OPEN = (*MOVING, "published")  # count as "this content is on or on its way to this account"
BACKOFF = [2, 10, 30, 120, 360]  # minutes
STALE = timedelta(minutes=30)


def note(db: Session, t: PublicationTarget, event: str, detail: str = "") -> None:
    db.add(PublicationLog(target_id=t.id, event=event, detail=detail[:1000]))


def notice(db: Session, owner: str, tone: str, text: str, link: str = "", key: str = "") -> None:
    """Tell the person once per key until they have read it."""
    if key and db.scalar(select(SocialNotice.id).where(SocialNotice.owner == owner, SocialNotice.key == key, SocialNotice.read.is_(False)).limit(1)):
        return
    db.add(SocialNotice(owner=owner, tone=tone, text=text[:600], link=link, key=key))


# ------------------------------------------------------------------ files
def media_of(m: StudioMedia, state: dict | None = None, save=None) -> Media:
    path = storage.local_path(m.key)

    def public() -> str:
        """Platforms download from a public address. Private files get a random one that lives only while posting."""
        if get_settings().s3_bucket:
            return storage.public_url(m.key)
        copies = (state if state is not None else {}).setdefault("public", {})
        key = copies.get(str(m.id))
        if not key or not storage.exists(key):
            key = f"social/{secrets.token_urlsafe(18)}/{m.id}{Path(m.key).suffix}"
            storage.put(key, path)
            copies[str(m.id)] = key
            if save:
                save(None)
        return storage.public_url(key)
    return Media(path, "video" if m.kind in ("video", "render") else "image", m.width or 0, m.height or 0, m.duration, m.size, public)


def files_of(db: Session, t: PublicationTarget) -> list[StudioMedia]:
    return [m for m in (db.get(StudioMedia, i) for i in (t.media_override or t.publication.media)) if m]


def drop_public(state: dict) -> None:
    for key in (state.pop("public", None) or {}).values():
        shutil.rmtree(storage.local_path(key).parent, ignore_errors=True)


def clean_public(older: timedelta = timedelta(days=3)) -> int:
    root, n = storage.media_root() / "social", 0
    for d in root.iterdir() if root.is_dir() else []:
        if time.time() - d.stat().st_mtime > older.total_seconds():
            shutil.rmtree(d, ignore_errors=True)
            n += 1
    return n


# ------------------------------------------------------------------ limits
def posted_today(db: Session, a: SocialAccount, fmt: str | None = None) -> int:
    since = now() - timedelta(hours=24)
    q = select(func.count(PublicationTarget.id)).where(PublicationTarget.account_id == a.id, PublicationTarget.published_at >= since)
    n = db.scalar(q.where(PublicationTarget.format == fmt) if fmt else q) or 0
    if a.ig_id and not fmt:
        n += db.scalar(select(func.count(PublishJob.id)).where(PublishJob.account_id == a.ig_id, PublishJob.published_at >= since)) or 0
    return n


def _before_start(db: Session, t: PublicationTarget) -> None:
    a, p = t.account, t.publication
    if not a.active:
        raise SocialError("This account is disconnected. Connect it again, then retry.", "reauth")
    if a.reauth_required:
        raise SocialError("This account needs signing in again.", "reauth")
    if not a.can_publish:
        raise SocialError(a.problem or "This account can't publish")
    if not (a.shared or a.owner == p.owner):
        raise SocialError("The person who scheduled this no longer has access to the account")
    if not p.confirmed_at:
        raise SocialError("This post was never confirmed by a person")
    if posted_today(db, a) >= a.daily_limit:
        raise SocialError(f"Your own limit of {a.daily_limit} posts in 24 hours for this account is reached", "retry", 3600)
    cap = DAY_CAP.get((a.platform, t.format))
    if cap and a.platform == "youtube":  # Google counts the whole app, not one channel
        used = db.scalar(select(func.count(PublicationTarget.id)).join(SocialAccount).where(SocialAccount.platform == "youtube", PublicationTarget.published_at >= now() - timedelta(hours=24))) or 0
        if used >= cap:
            raise SocialError(f"YouTube allows {cap} uploads a day for this app", "retry", 3600)
    elif cap and posted_today(db, a, t.format) >= cap:
        raise SocialError(f"{LABELS[a.platform]} allows {cap} of these in 24 hours", "retry", 3600)
    files = files_of(db, t)
    if len(files) != len(t.media_override or p.media) or any(not storage.exists(m.key) for m in files):
        raise SocialError("A file of this post was deleted")
    errors, _ = ADAPTERS[a.platform].check(t.format, [media_of(m) for m in files], t.fields)
    if errors:
        raise SocialError("; ".join(errors))


# ------------------------------------------------------------------ one step
def run_step(tid: int) -> None:
    with session_scope() as db:
        t = db.get(PublicationTarget, tid)
        if t is None or t.claimed_at is None or t.status not in MOVING:
            return
        a, p, state = t.account, t.publication, dict(t.state or {})
        adapter = ADAPTERS[a.platform]
        fresh = not state
        try:
            if fresh:
                _before_start(db, t)
            token = adapter.token(db, a)
        except SocialError as e:
            _failed(db, t, e)
            return
        except Exception as e:  # noqa: BLE001
            log.exception("target %s could not start", tid)
            _failed(db, t, SocialError(f"Something went wrong before posting: {type(e).__name__}", "retry"))
            return
        t.status = "uploading" if fresh or a.platform == "youtube" and not state.get("video") else "processing"
        if fresh:
            note(db, t, "started")
        db.commit()
        rows, cover = files_of(db, t), db.get(StudioMedia, t.fields.get("cover_id") or p.cover_id or 0)

        def save(progress: int | None) -> None:
            with session_scope() as s:
                s.execute(update(PublicationTarget).where(PublicationTarget.id == tid).values(state=dict(state), claimed_at=now(), **({"progress": progress} if progress is not None else {})))

        post = Post(t.format, dict(t.fields), [media_of(m, state, save) for m in rows], media_of(cover, state, save) if cover else None, p.ai_generated, state, save, a, token)
    try:
        done, err = adapter.step(post), None
    except SocialError as e:
        done, err = None, e
    except storage.StorageError as e:
        done, err = None, SocialError(str(e))
    except Exception as e:  # noqa: BLE001 - recorded and shown; never lost in a worker log
        log.exception("target %s failed", tid)
        done, err = None, SocialError(f"Unexpected problem while posting: {type(e).__name__}", "unclear" if state.get("sending") else "retry")
    with session_scope() as db:
        t = db.get(PublicationTarget, tid)
        t.state = dict(state)
        if err:
            _failed(db, t, err)
            return
        t.claimed_at, t.last_error = None, ""
        t.external_id, t.permalink = done.external_id or t.external_id, done.permalink or t.permalink
        if done.status == "published":
            drop_public(state)
            t.state, t.status, t.published_at, t.next_attempt_at, t.progress, t.note = dict(state), "published", now(), None, 100, done.note
            t.account.last_error, t.account.last_sync_at = "", now()
            note(db, t, "published", done.permalink)
            if done.note:
                notice(db, t.publication.owner, "warn", f"{t.publication.title}: {done.note}", f"/publish/{t.publication_id}")
        else:
            if t.status != "processing":
                note(db, t, "processing", f"{LABELS[t.account.platform]} is processing it")
            t.status, t.next_attempt_at = "processing", now() + timedelta(seconds=done.wait)


def _failed(db: Session, t: PublicationTarget, e: SocialError) -> None:
    a, where = t.account, f"{LABELS[t.account.platform]}, {t.account.name}"
    t.claimed_at, t.last_error = None, str(e)[:1000]
    if e.kind == "reauth":
        t.status, t.next_attempt_at = "needs_reauth", None
        a.reauth_required = a.active
        a.last_error = str(e)[:500]
        if a.ig_id:
            from ..models import InstagramAccount

            row = db.get(InstagramAccount, a.ig_id)
            row.reauth_required, row.last_error = row.active, a.last_error
        note(db, t, "needs_reauth", str(e))
        notice(db, t.publication.owner, "bad", f"{t.publication.title} is waiting: sign in to {where} again.", "/accounts", f"reauth-{a.id}")
        return
    t.attempts += 1
    if e.kind == "retry" and t.attempts < get_settings().social_max_attempts:
        wait = e.wait or BACKOFF[min(t.attempts - 1, len(BACKOFF) - 1)] * 60
        t.status, t.next_attempt_at = "queued", now() + timedelta(seconds=wait)
        note(db, t, "will_retry", f"{e} (next try in {max(1, round(wait / 60))} min)")
        return
    t.status, t.next_attempt_at = "failed", None
    if e.kind == "unclear":
        t.state = {**(t.state or {}), "unclear": True}
    state = dict(t.state or {})
    drop_public(state)
    t.state = state
    note(db, t, "failed", str(e))
    notice(db, t.publication.owner, "bad", f"{t.publication.title} wasn't posted to {where}: {e}", f"/publish/{t.publication_id}", f"failed-{t.id}-{t.attempts}")


# ------------------------------------------------------------------ scheduler
def claim(tid: int, at: datetime | None = None) -> bool:
    """Exactly one worker may take a target."""
    at = at or now()
    with session_scope() as db:
        r = db.execute(update(PublicationTarget).where(PublicationTarget.id == tid, PublicationTarget.claimed_at.is_(None), PublicationTarget.status.in_(MOVING), PublicationTarget.next_attempt_at <= at).values(claimed_at=at))
    if r.rowcount == 1:
        enqueue("social_publish", target_id=tid)
        return True
    return False


def tick(at: datetime | None = None) -> dict:
    at = at or now()
    with session_scope() as db:
        stale = db.execute(update(PublicationTarget).where(PublicationTarget.claimed_at < at - STALE, PublicationTarget.status.in_(MOVING)).values(claimed_at=None, next_attempt_at=at)).rowcount
        due = list(db.scalars(select(PublicationTarget.id).where(PublicationTarget.status.in_(MOVING), PublicationTarget.claimed_at.is_(None), PublicationTarget.next_attempt_at <= at).order_by(PublicationTarget.next_attempt_at).limit(100)).all())
    out = {"released": stale, "claimed": [i for i in due if claim(i, at)]}
    from . import stats

    out.update(stats.housekeeping(at))
    return out


def expiring(a: SocialAccount) -> int | None:
    """Days until the person has to act. Google renews by itself, so its short token doesn't count."""
    if a.platform == "youtube" or not a.expires_at:
        return None
    return (utc(a.expires_at) - datetime.now(timezone.utc)).days
