from __future__ import annotations

import secrets
from calendar import monthrange
from datetime import date, datetime, time, timedelta, timezone
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..jobs import enqueue
from ..models import InstagramAccount, OAuthState, PublishJob, PublishStatus, Reel, ReelStatus, ScheduleSlot, Series
from ..security import TokenCryptoError, decrypt_token, encrypt_token
from ..serializers import account as ser_acct, publish_job as ser_pj
from ..services import instagram as ig, scheduler
from ..services.approvals import ApprovalRequired, require_approval

router = APIRouter(prefix="/api", tags=["publishing"])
oauth_router = APIRouter(prefix="/api", tags=["oauth"])  # no studio auth: Instagram redirects here


@router.get("/instagram/accounts")
def accounts(db: Session = Depends(get_db)):
    s = get_settings()
    return {"configured": bool(s.instagram_app_id and s.instagram_app_secret and s.app_secret_key),
            "redirect_uri": s.instagram_redirect_uri, "scopes": s.instagram_scopes.split(","),
            "accounts": [ser_acct(a) for a in db.scalars(select(InstagramAccount).order_by(InstagramAccount.id)).all()]}


@router.get("/instagram/connect")
def connect(db: Session = Depends(get_db)):
    s = get_settings()
    if not (s.instagram_app_id and s.instagram_app_secret):
        raise HTTPException(409, "Set INSTAGRAM_APP_ID and INSTAGRAM_APP_SECRET (Meta app with Instagram Login) first.")
    if not s.app_secret_key:
        raise HTTPException(409, "Set APP_SECRET_KEY first so access tokens can be encrypted at rest.")
    state = secrets.token_urlsafe(24)
    db.add(OAuthState(state=state))
    return {"url": ig.authorize_url(state)}


@oauth_router.get("/instagram/callback")
def callback(code: str | None = None, state: str | None = None, error: str | None = None,
             error_description: str | None = None, db: Session = Depends(get_db)):
    web = get_settings().web_origin.rstrip("/")

    def back(**q):
        return RedirectResponse(f"{web}/instagram?{urlencode(q)}")
    if error:
        return back(error=error_description or error)
    st = db.get(OAuthState, state or "")
    created = st.created_at.replace(tzinfo=timezone.utc) if st and st.created_at.tzinfo is None else (st.created_at if st else None)
    if not st or st.used or datetime.now(timezone.utc) - created > timedelta(minutes=15):
        return back(error="Login session expired or invalid. Please try connecting again.")
    st.used = True
    if not code:
        return back(error="No authorisation code returned")
    try:
        with ig.http_client() as c:
            short = ig.exchange_code(code, c)
            long = ig.long_lived(short["access_token"], c)
            me = ig.InstagramClient(long["access_token"], c).me()
    except (ig.IGError, KeyError) as e:
        return back(error=str(e))
    ig_id = str(me.get("user_id") or short["user_id"])
    acct = db.scalar(select(InstagramAccount).where(InstagramAccount.ig_user_id == ig_id))
    try:
        token_enc = encrypt_token(long["access_token"])
    except TokenCryptoError as e:
        return back(error=str(e))
    if acct is None:
        acct = InstagramAccount(ig_user_id=ig_id, access_token_enc=token_enc)
        db.add(acct)
    acct.access_token_enc, acct.token_expires_at = token_enc, long["expires_at"]
    acct.token_refreshed_at = datetime.now(timezone.utc)
    acct.username, acct.account_type = me.get("username", ""), me.get("account_type", "")
    acct.followers_count, acct.scopes, acct.active = me.get("followers_count"), short.get("permissions", []), True
    return back(connected=acct.username or ig_id)


@router.delete("/instagram/accounts/{account_id}")
def disconnect(account_id: int, db: Session = Depends(get_db)):
    a = db.get(InstagramAccount, account_id) or _404()
    a.active, a.access_token_enc = False, ""
    for pj in db.scalars(select(PublishJob).where(PublishJob.account_id == a.id, PublishJob.status.in_(
            [PublishStatus.scheduled.value, PublishStatus.retry_wait.value]))):
        pj.status = PublishStatus.cancelled.value
        pj.history = [*pj.history, {"t": datetime.now(timezone.utc).isoformat(), "event": "cancelled", "detail": "account disconnected"}]
    return ser_acct(a)


@router.get("/instagram/accounts/{account_id}/limit")
def limit(account_id: int, db: Session = Depends(get_db)):
    a = db.get(InstagramAccount, account_id) or _404()
    if not a.active:
        raise HTTPException(409, "Account disconnected")
    try:
        with ig.http_client() as c:
            return ig.InstagramClient(decrypt_token(a.access_token_enc), c).publishing_limit(a.ig_user_id)
    except (ig.IGError, TokenCryptoError) as e:
        raise HTTPException(502, str(e)) from e


# ------------------------------------------------------------------ publish jobs
@router.get("/publish-jobs")
def list_jobs(status: str | None = None, db: Session = Depends(get_db)):
    q = select(PublishJob).order_by(PublishJob.scheduled_at.desc()).limit(300)
    if status:
        q = q.where(PublishJob.status.in_(status.split(",")))
    return [ser_pj(p, db.get(Reel, p.reel_id)) for p in db.scalars(q).all()]


@router.post("/publish-jobs/{job_id}/retry")
def retry(job_id: int, db: Session = Depends(get_db)):
    pj = db.get(PublishJob, job_id) or _404()
    if pj.status not in (PublishStatus.failed.value, PublishStatus.retry_wait.value):
        raise HTTPException(409, f"Job is {pj.status}")
    reel = db.get(Reel, pj.reel_id)
    try:
        appr = require_approval(db, reel)
    except ApprovalRequired as e:
        raise HTTPException(409, str(e)) from e
    pj.approval_id, pj.attempts = appr.id, 0
    pj.status, pj.next_attempt_at = PublishStatus.publishing.value, datetime.now(timezone.utc)
    pj.history = [*pj.history, {"t": datetime.now(timezone.utc).isoformat(), "event": "manual_retry", "detail": ""}]
    db.commit()
    return {"job_id": enqueue("publish", reel_id=reel.id, publish_job_id=pj.id), "publish_job": ser_pj(pj, reel)}


@router.post("/publish-jobs/{job_id}/cancel")
def cancel(job_id: int, db: Session = Depends(get_db)):
    pj = db.get(PublishJob, job_id) or _404()
    if pj.status not in (PublishStatus.scheduled.value, PublishStatus.retry_wait.value, PublishStatus.failed.value):
        raise HTTPException(409, f"Can't cancel a job that is {pj.status}")
    pj.status = PublishStatus.cancelled.value
    pj.history = [*pj.history, {"t": datetime.now(timezone.utc).isoformat(), "event": "cancelled", "detail": "by editor"}]
    reel = db.get(Reel, pj.reel_id)
    if reel.status == ReelStatus.scheduled.value:
        reel.status = ReelStatus.approved.value
    return ser_pj(pj, reel)


# ------------------------------------------------------------------ calendar + weekly slots
@router.get("/calendar")
def calendar(month: str | None = None, db: Session = Depends(get_db)):
    pol = scheduler.policy(db)
    zone = ZoneInfo(pol.timezone)
    today = datetime.now(zone).date()
    y, m = (int(x) for x in (month or f"{today:%Y-%m}").split("-"))
    first, last = date(y, m, 1), date(y, m, monthrange(y, m)[1])
    a = datetime.combine(first, time.min, zone).astimezone(timezone.utc)
    b = datetime.combine(last + timedelta(days=1), time.min, zone).astimezone(timezone.utc)
    jobs = db.scalars(select(PublishJob).where(PublishJob.scheduled_at >= a, PublishJob.scheduled_at < b)).all()
    series = {s.id: s for s in db.scalars(select(Series)).all()}
    slots = db.scalars(select(ScheduleSlot).order_by(ScheduleSlot.weekday, ScheduleSlot.time_local)).all()
    projected = []
    d = first
    while d <= last:
        for sl in slots:
            if sl.enabled and sl.weekday == d.weekday():
                ser = series.get(sl.series_id)
                projected.append({"date": d.isoformat(), "time": sl.time_local, "slot_id": sl.id,
                                  "series": ser.title if ser else "Any series", "color": ser.color if ser else "#999"})
        d += timedelta(days=1)
    return {"month": f"{y:04d}-{m:02d}", "timezone": pol.timezone, "today": today.isoformat(),
            "jobs": [{**ser_pj(j, db.get(Reel, j.reel_id)),
                      "local": j.scheduled_at.replace(tzinfo=timezone.utc).astimezone(zone).strftime("%Y-%m-%d %H:%M")
                      if j.scheduled_at.tzinfo is None else j.scheduled_at.astimezone(zone).strftime("%Y-%m-%d %H:%M")} for j in jobs],
            "slots": projected}


def _slot(sl: ScheduleSlot, db: Session) -> dict:
    ser = db.get(Series, sl.series_id) if sl.series_id else None
    return {"id": sl.id, "weekday": sl.weekday, "time_local": sl.time_local, "series_id": sl.series_id,
            "series": ser.title if ser else None, "account_id": sl.account_id, "enabled": sl.enabled}


@router.get("/slots")
def list_slots(db: Session = Depends(get_db)):
    return [_slot(s, db) for s in db.scalars(select(ScheduleSlot).order_by(ScheduleSlot.weekday, ScheduleSlot.time_local)).all()]


class SlotIn(BaseModel):
    weekday: int = Field(ge=0, le=6)
    time_local: str = Field(pattern=r"^\d{2}:\d{2}$")
    series_id: int | None = None
    account_id: int | None = None
    enabled: bool = True


@router.post("/slots")
def create_slot(body: SlotIn, db: Session = Depends(get_db)):
    sl = ScheduleSlot(**body.model_dump())
    db.add(sl)
    db.flush()
    return _slot(sl, db)


class SlotPatch(BaseModel):
    weekday: int | None = Field(default=None, ge=0, le=6)
    time_local: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    series_id: int | None = None
    account_id: int | None = None
    enabled: bool | None = None


@router.patch("/slots/{slot_id}")
def patch_slot(slot_id: int, body: SlotPatch, db: Session = Depends(get_db)):
    sl = db.get(ScheduleSlot, slot_id) or _404()
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(sl, k, v)
    return _slot(sl, db)


@router.delete("/slots/{slot_id}")
def delete_slot(slot_id: int, db: Session = Depends(get_db)):
    sl = db.get(ScheduleSlot, slot_id) or _404()
    db.delete(sl)
    return {"deleted": slot_id}


def _404():
    raise HTTPException(404, "Not found")
