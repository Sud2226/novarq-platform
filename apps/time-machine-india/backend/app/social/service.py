"""Accounts, posts and destinations: everything that happens before the engine takes over."""
from __future__ import annotations

import hashlib
import re
import secrets
from datetime import date, datetime, timedelta, timezone
from datetime import time as clock
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import cv2
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import storage
from ..config import get_settings
from ..models import OAuthState, PublishJob, Reel, ReelStatus
from ..security import encrypt_token
from ..services.approvals import current_approval
from ..studio import files as studio_files
from ..studio.models import StudioMedia, StudioProject
from ..trends.util import audit, now, utc
from . import engine
from .access import Me, mirror_instagram, seen
from .adapters import ADAPTERS, Found, SocialError
from .models import Publication, PublicationStat, PublicationTarget, SocialAccount, SocialAccountStat
from .platforms import LABELS, RULES, formats_for, pick_format

QUEUE_TIMES = ["10:00", "19:30"]


class Problem(ValueError):
    """Something the person can fix; shown as is."""


# ------------------------------------------------------------------ connecting accounts
def begin(db: Session, platform: str, who: Me, redirect_uri: str, reconnect: int | None = None) -> str:
    ad = ADAPTERS[platform]
    if platform == "instagram":
        raise Problem("Instagram connects through its own sign-in")
    if why := ad.ready(db):
        raise Problem(why)
    st = OAuthState(state=secrets.token_urlsafe(24), platform=platform, owner=who.id, owner_name=who.name[:120], return_to="/accounts", redirect_uri=redirect_uri, verifier=secrets.token_urlsafe(64), expected_account_id=reconnect)
    db.add(st)
    db.flush()
    return ad.authorize_url(db, st.state, st.verifier, st.redirect_uri)


def take_state(db: Session, platform: str, state: str | None, who: Me | None) -> OAuthState:
    """Single use, 15 minutes, and only for the person who started it."""
    st = db.get(OAuthState, state or "") if state else None
    if st is None or st.used or st.platform != platform or now() - utc(st.created_at) > timedelta(minutes=15):
        raise Problem("This sign-in expired. Please start again.")
    st.used = True
    if who and st.owner != who.id:
        raise Problem("This sign-in was started by someone else.")
    return st


def store(db: Session, platform: str, found: list[Found], owner: str, owner_name: str) -> tuple[list[SocialAccount], list[str]]:
    saved, refused = [], []
    limit = get_settings().social_accounts_per_user
    for f in found:
        a = db.scalar(select(SocialAccount).where(SocialAccount.platform == platform, SocialAccount.external_id == f.external_id))
        if a and a.active and a.owner not in ("", owner):
            refused.append(f"{f.name} is already connected by another person here. Ask them to share it with the team.")
            continue
        mine = db.scalar(select(func.count(SocialAccount.id)).where(SocialAccount.owner == owner, SocialAccount.active.is_(True))) or 0
        if limit and mine >= limit and not (a and a.active):
            refused.append(f"{f.name} wasn't connected: your plan allows {limit} accounts.")
            continue
        if a is None:
            a = SocialAccount(platform=platform, external_id=f.external_id)
            db.add(a)
        elif not a.active and a.owner != owner:  # somebody else's old connection: nothing of theirs carries over
            a.shared, a.label, a.defaults = False, "", {}
        a.owner, a.owner_name, a.active, a.connected_at = owner, owner_name, True, now()
        for k in ("name", "handle", "account_type", "avatar_url", "url", "scopes", "can_publish", "problem", "expires_at"):
            setattr(a, k, getattr(f, k))
        a.token_enc, a.stats, a.last_sync_at = encrypt_token(f.token) if f.token else "", {**(a.stats or {}), **f.stats}, now()
        if f.refresh:
            a.refresh_enc = encrypt_token(f.refresh)
        a.reauth_required, a.last_error = False, ""
        db.flush()
        ensure_default(db, platform, owner)
        saved.append(a)
    return saved, refused


def claim_instagram(db: Session, ig_ids: list[int], owner: str, owner_name: str, private: bool) -> None:
    """After the existing Instagram sign-in: give new connections to the person who made them."""
    before = {a.ig_id for a in db.scalars(select(SocialAccount).where(SocialAccount.platform == "instagram")).all()}
    mirror_instagram(db)
    for a in db.scalars(select(SocialAccount).where(SocialAccount.ig_id.in_(ig_ids))).all():
        if a.ig_id not in before or a.owner not in ("", owner):
            a.owner, a.owner_name, a.shared = owner, owner_name, not private


def ensure_default(db: Session, platform: str, owner: str) -> None:
    rows = db.scalars(select(SocialAccount).where(SocialAccount.platform == platform, SocialAccount.owner == owner, SocialAccount.active.is_(True)).order_by(SocialAccount.id)).all()
    if rows and not any(r.is_default for r in rows):
        rows[0].is_default = True


def disconnect(db: Session, a: SocialAccount, who: Me) -> str:
    message = ADAPTERS[a.platform].disconnect(db, a)
    a.active, a.is_default, a.reauth_required, a.last_error = False, False, False, ""
    n = 0
    for t in db.scalars(select(PublicationTarget).where(PublicationTarget.account_id == a.id, PublicationTarget.status.in_([*engine.MOVING, "needs_reauth"]), PublicationTarget.claimed_at.is_(None))).all():
        t.status, t.next_attempt_at = "cancelled", None
        engine.note(db, t, "cancelled", "account disconnected")
        n += 1
    if a.platform == "youtube":  # YouTube's rules: its numbers may not be kept after access ends
        for s in db.scalars(select(SocialAccountStat).where(SocialAccountStat.account_id == a.id)).all():
            db.delete(s)
        ids = db.scalars(select(PublicationTarget.id).where(PublicationTarget.account_id == a.id)).all()
        for s in db.scalars(select(PublicationStat).where(PublicationStat.target_id.in_(ids))).all():
            db.delete(s)
        for t in db.scalars(select(PublicationTarget).where(PublicationTarget.account_id == a.id)).all():
            t.stats, t.stats_at = {}, None
    ensure_default(db, a.platform, a.owner)
    audit(db, who.name, "social_disconnected", f"{a.platform} {a.name}")
    return " ".join(x for x in [f"{n} planned posts were cancelled." if n else "", message] if x)


def refresh(db: Session, a: SocialAccount) -> None:
    try:
        ad = ADAPTERS[a.platform]
        ad.profile(db, a, ad.token(db, a))
        a.reauth_required, a.last_error, a.last_sync_at = False, "", now()
    except SocialError as e:
        a.last_error = str(e)[:500]
        a.reauth_required = a.reauth_required or e.kind == "reauth"
        raise


# ------------------------------------------------------------------ content
def _cover(db: Session, m: StudioMedia) -> int | None:
    """The cover made with a finished video, as a picture of its own."""
    if m.meta.get("cover_media") and db.get(StudioMedia, m.meta["cover_media"]):
        return m.meta["cover_media"]
    key = m.meta.get("cover_key")
    img = cv2.imread(str(storage.local_path(key))) if key and storage.exists(key) else None
    if img is None:
        return None
    c = studio_files.save_image(db, img, origin="render", project_id=m.project_id, name=f"{m.name} cover"[:200])
    m.meta = {**m.meta, "cover_media": c.id}
    return c.id


def _from_reel(db: Session, r: Reel) -> StudioMedia:
    """A copy, so the series keeps its own file."""
    for m in db.scalars(select(StudioMedia).where(StudioMedia.kind == "render", StudioMedia.name == f"reel {r.id}")).all():
        if m.meta.get("from") == r.video_key and storage.exists(m.key):
            return m
    key = studio_files.new_key("mp4")
    storage.put(key, storage.local_path(r.video_key))
    info = studio_files.probe(storage.local_path(key))
    v = info["video"] or {}
    m = StudioMedia(kind="render", origin="render", key=key, mime="video/mp4", name=f"reel {r.id}", width=v.get("width"), height=v.get("height"), duration=info["duration"], size=storage.local_path(key).stat().st_size, meta={"from": r.video_key, "cover_key": r.cover_key})
    db.add(m)
    db.flush()
    return m


def content(db: Session, source: dict) -> dict:
    """{kind, media, cover_id, title, text, ai}: what a source gives to a new post."""
    kind, sid = source.get("type"), source.get("id")
    if kind == "project":
        p = db.get(StudioProject, sid or 0)
        m = db.get(StudioMedia, p.render_id) if p and p.render_id else None
        if m is None:
            raise Problem("Finish this project first: it has no video or slides yet")
        text = "\n\n".join(x for x in [p.story.get("concept", ""), p.story.get("narrative", ""), p.story.get("caption", "")] if x) or p.idea
        if m.kind == "export":
            return {"kind": "carousel" if len(m.meta["slides"]) > 1 else "image", "media": m.meta["slides"], "cover_id": None, "title": p.title, "text": text, "ai": True}
        return {"kind": "video", "media": [m.id], "cover_id": _cover(db, m), "title": p.title, "text": text, "ai": True}
    if kind == "reel":
        r = db.get(Reel, sid or 0)
        if r is None or r.status not in (ReelStatus.approved.value, ReelStatus.scheduled.value, ReelStatus.published.value) or current_approval(db, r) is None:
            raise Problem("Only an approved reel can be posted. Approve it in the approval queue first.")
        m = _from_reel(db, r)
        return {"kind": "video", "media": [m.id], "cover_id": _cover(db, m), "title": r.title, "text": r.caption, "ai": True}
    ids = source.get("ids") or []
    rows = [db.get(StudioMedia, i) for i in ids]
    if not rows or any(m is None for m in rows):
        raise Problem("Choose a file first")
    videos = [m for m in rows if m.kind in ("video", "render")]
    if videos and len(rows) > 1:
        raise Problem("Choose one video, or up to 10 pictures")
    if any(m.kind not in ("video", "render", "image") for m in rows) or len(rows) > 10:
        raise Problem("Choose one video, or up to 10 pictures")
    name = re.sub(r"\.\w{2,4}$", "", rows[0].name) or "New post"
    return {"kind": "video" if videos else "carousel" if len(rows) > 1 else "image", "media": ids, "cover_id": _cover(db, videos[0]) if videos else None, "title": name[:200], "text": rows[0].prompt, "ai": any(m.origin in ("generated", "render", "composed") for m in rows)}


def fingerprint(db: Session, ids: list[int]) -> str:
    h = hashlib.sha256()
    for i in ids:
        with open(storage.local_path(db.get(StudioMedia, i).key), "rb") as f:
            h.update(hashlib.file_digest(f, "sha256").digest())
    return h.hexdigest()


def create(db: Session, source: dict, who: Me, title: str = "", text: str = "") -> Publication:
    c = content(db, source)
    p = Publication(owner=who.id, owner_name=who.name[:120], title=(title or c["title"])[:200], kind=c["kind"], source=source, media=c["media"], cover_id=c["cover_id"], text=(text or c["text"] or "")[:20000], fingerprint=fingerprint(db, c["media"]), ai_generated=c["ai"])
    db.add(p)
    db.flush()
    return p


# ------------------------------------------------------------------ destinations
def shape(db: Session, ids: list[int]) -> tuple[float | None, float | None]:
    m = db.get(StudioMedia, ids[0])
    return m.duration, (m.width / m.height if m.width and m.height else None)


def default_fields(p: Publication, a: SocialAccount, fmt: str, db: Session) -> dict:
    d = a.defaults or {}
    tags = [t for t in d.get("hashtags") or []]
    source = db.get(StudioProject, p.source.get("id") or 0) if p.source.get("type") == "project" else None
    reel = db.get(Reel, p.source.get("id") or 0) if p.source.get("type") == "reel" else None
    caption = (source.story.get("caption") if source else reel.caption if reel else "") or ""
    more = (source.story.get("hashtags") if source else reel.hashtags if reel else []) or []
    tags = list(dict.fromkeys([*more, *tags]))[:30]
    if a.platform == "youtube":
        return {"title": re.sub(r"[<>]", "", p.title)[:100], "description": re.sub(r"[<>]", "", "\n\n".join(x for x in [caption, chapters(db, p), " ".join(tags[:3])] if x))[:4900], "tags": [t.lstrip("#") for t in tags[:12]], "category": d.get("category", "22"),
                "privacy": d.get("privacy", "public"), "made_for_kids": d.get("made_for_kids"), "notify": True}
    out = {"caption": "" if fmt == "story" else caption, "hashtags": [] if fmt == "story" else tags}
    if a.platform == "facebook" and fmt in ("video", "reel"):
        out["title"] = p.title[:255]
    if a.platform == "instagram" and fmt == "reel":
        out["share_to_feed"] = d.get("share_to_feed", True)
    return out


def chapters(db: Session, p: Publication) -> str:
    """YouTube chapter list for a long video, taken from the finished file's real times."""
    m = db.get(StudioMedia, p.media[0]) if p.kind == "video" else None
    rows = (m.meta or {}).get("chapters") or [] if m else []
    if len(rows) < 3 or rows[0]["at"] > 0:
        return ""
    t = lambda s: f"{int(s) // 3600}:{int(s) // 60 % 60:02d}:{int(s) % 60:02d}" if s >= 3600 else f"{int(s) // 60}:{int(s) % 60:02d}"  # noqa: E731
    return "\n".join(f"{t(r['at'])} {re.sub(r'[<>]', '', r['title'])}" for r in rows)


def add_targets(db: Session, p: Publication, accounts: list[SocialAccount]) -> list[str]:
    have, skipped = {t.account_id for t in p.targets}, []
    secs, ratio = shape(db, p.media)
    for a in accounts:
        if a.id in have:
            continue
        fmt = pick_format(a.platform, p.kind, secs, ratio)
        if not a.active or fmt is None:
            skipped.append(f"{a.name}: {'it is disconnected' if not a.active else f'{LABELS[a.platform]} has no post type for this content'}")
            continue
        p.targets.append(PublicationTarget(account=a, format=fmt, fields=default_fields(p, a, fmt, db), timezone=a.defaults.get("timezone") or get_settings().timezone, state={}, stats={}))
    db.flush()
    return skipped


def duplicate_of(db: Session, t: PublicationTarget) -> str:
    """Says where the same content already is, for the same account."""
    p = t.publication
    x = db.scalar(select(PublicationTarget).join(Publication).where(Publication.fingerprint == p.fingerprint, PublicationTarget.account_id == t.account_id, PublicationTarget.id != t.id, PublicationTarget.status.in_(engine.OPEN + ("needs_reauth",))).limit(1))
    if x:
        return f"The same content {'was posted to' if x.status == 'published' else 'is already planned for'} {t.account.name}" + (f" on {utc(x.published_at):%d %b %Y}" if x.published_at else "")
    if p.source.get("type") == "reel" and t.account.ig_id:
        j = db.scalar(select(PublishJob).where(PublishJob.reel_id == p.source["id"], PublishJob.account_id == t.account.ig_id, PublishJob.status.in_(["scheduled", "publishing", "retry_wait", "published"])).limit(1))
        if j:
            return f"This reel {'was posted to' if j.status == 'published' else 'is already scheduled for'} {t.account.name} from the series calendar"
    return ""


def review(db: Session, t: PublicationTarget) -> dict:
    """Everything that would stop this post or surprise the person."""
    a, files = t.account, engine.files_of(db, t)
    errors, warnings = ADAPTERS[a.platform].check(t.format, [engine.media_of(m) for m in files], t.fields) if files else (["The files of this post were deleted"], [])
    if not a.active or a.reauth_required:
        errors.insert(0, "Connect this account again first")
    elif not a.can_publish:
        errors.insert(0, a.problem or "This account can't publish")
    if t.fields.get("warnings"):
        warnings += t.fields["warnings"]
    warnings_note = RULES[a.platform][t.format].note
    if a.platform == "facebook" and t.publication.ai_generated:
        warnings_note = f"{warnings_note} Facebook's API has no AI label, so say in the text that visuals are AI-made if viewers could mistake them for real.".strip()
    return {"errors": errors, "warnings": warnings, "note": warnings_note, "duplicate": duplicate_of(db, t)}


def local_time(value: str, tz: str) -> datetime:
    try:
        when = datetime.strptime(value, "%Y-%m-%dT%H:%M").replace(tzinfo=ZoneInfo(tz)).astimezone(timezone.utc)
    except (ValueError, ZoneInfoNotFoundError) as e:
        raise Problem("Choose a date and time") from e
    if when < now() + timedelta(minutes=1):
        raise Problem("Choose a time in the future, or publish now")
    if when > now() + timedelta(days=365):
        raise Problem("Choose a time within the next year")
    return when


def queue_time(db: Session, a: SocialAccount, taken: set[datetime] | None = None) -> datetime:
    """The next free posting time of this account."""
    zone = ZoneInfo(a.defaults.get("timezone") or get_settings().timezone)
    busy = {utc(x) for x in db.scalars(select(PublicationTarget.scheduled_at).where(PublicationTarget.account_id == a.id, PublicationTarget.status.in_(engine.MOVING), PublicationTarget.scheduled_at.is_not(None))).all()} | (taken or set())
    today: date = now().astimezone(zone).date()
    for d in range(120):
        for hhmm in sorted(a.defaults.get("queue_times") or QUEUE_TIMES):
            h, m = map(int, hhmm.split(":"))
            at = datetime.combine(today + timedelta(days=d), clock(h, m), zone).astimezone(timezone.utc)
            if at > now() + timedelta(minutes=5) and all(abs(at - b) > timedelta(minutes=30) for b in busy):
                return at
    raise Problem("The queue of this account is full for the next 120 days")


def plan(db: Session, t: PublicationTarget, when: str, at: str = "", tz: str = "", allow_duplicate: bool = False) -> None:
    """Put one destination on its way. The publication must be confirmed by a person first."""
    if t.status not in ("draft", "scheduled", "queued", "cancelled", "failed") or (t.state or {}).get("video") or (t.state or {}).get("container"):
        raise Problem("This post has already started")
    r = review(db, t)
    if r["errors"]:
        raise Problem(f"{t.account.name}: {r['errors'][0]}")
    if r["duplicate"] and not allow_duplicate:
        raise Problem(f"{r['duplicate']}. Confirm that you want it there twice.")
    if tz:
        t.timezone = tz
    due = now() if when == "now" else queue_time(db, t.account) if when == "queue" else local_time(at, t.timezone)
    day0 = datetime.combine(due.astimezone(ZoneInfo(t.timezone)).date(), clock(0), ZoneInfo(t.timezone)).astimezone(timezone.utc)
    same = db.scalar(select(func.count(PublicationTarget.id)).where(PublicationTarget.account_id == t.account_id, PublicationTarget.id != t.id, PublicationTarget.status.in_(engine.OPEN), PublicationTarget.scheduled_at >= day0, PublicationTarget.scheduled_at < day0 + timedelta(days=1))) or 0
    if same >= t.account.daily_limit:
        raise Problem(f"{t.account.name} already has {same} posts that day, which is its limit. Choose another day, or raise the limit in the account's settings")
    t.scheduled_at = t.next_attempt_at = due
    t.status, t.attempts, t.last_error, t.state, t.progress, t.claimed_at = "queued" if when == "now" else "scheduled", 0, "", {}, 0, None
    engine.note(db, t, "queued" if when == "now" else "scheduled", f"{due.astimezone(ZoneInfo(t.timezone)):%d %b %Y %H:%M} {t.timezone}" + (" (same content allowed again)" if r["duplicate"] else ""))
    db.flush()


def visible_accounts(db: Session, who: Me) -> list[SocialAccount]:
    mirror_instagram(db)
    return list(db.scalars(select(SocialAccount).where(seen(who)).order_by(SocialAccount.active.desc(), SocialAccount.platform, SocialAccount.id)).all())


def next_formats(p: Publication, a: SocialAccount) -> list[str]:
    return formats_for(a.platform, p.kind)

