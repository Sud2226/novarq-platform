from __future__ import annotations

import secrets
from calendar import monthrange
from datetime import date, datetime, time, timedelta, timezone
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..jobs import enqueue
from ..models import InstagramAccount, OAuthState, PublishJob, PublishStatus, Reel, ReelStatus, ScheduleSlot, Series
from ..security import TokenCryptoError, decrypt_token, encrypt_token
from ..serializers import account as ser_acct, publish_job as ser_pj
from ..services import ig_integration as igsvc, instagram as ig, scheduler
from ..services.ig_config import resolve, web_base
from ..services.approvals import ApprovalRequired, require_approval
from ..social import access
from ..social.models import SocialAccount

router = APIRouter(prefix="/api", tags=["publishing"])
oauth_router = APIRouter(prefix="/api", tags=["oauth"])  # no studio auth: Meta redirects here


@router.get("/instagram/accounts")
def accounts(request: Request, db: Session = Depends(get_db, scope="function")):
    cfg = resolve(db)
    mine = access.instagram_ids(db, request)
    default = igsvc.default_account(db)
    return {"configured": cfg.ready, "source": cfg.source, "redirect_uri": cfg.redirect_uri, "scopes": cfg.scopes,
            "default_account_id": default.id if default and default.id in mine else None,
            "accounts": [{**ser_acct(a), **igsvc.account_view(db, a, cfg)}
                         for a in db.scalars(select(InstagramAccount).where(InstagramAccount.id.in_(mine)).order_by(InstagramAccount.id)).all()]}


@router.get("/instagram/connect")
def connect(request: Request, account_id: int | None = None, return_to: str = "", db: Session = Depends(get_db, scope="function")):
    """Start Unified Login (Facebook Login for Business). `account_id` = reauthorize that account."""
    cfg = resolve(db)
    if cfg.secret_error:
        raise HTTPException(409, cfg.secret_error)
    if not cfg.credentials_complete:
        raise HTTPException(409, "Save the Meta App ID and App Secret in Settings → Integrations → Instagram first.")
    if not cfg.config_id:
        raise HTTPException(409, "Save the Unified Login Configuration ID in Settings → Integrations → Instagram first.")
    if not cfg.encryption_ready:
        raise HTTPException(409, "Set APP_SECRET_KEY on the server first so access tokens can be encrypted at rest.")
    if account_id is not None:
        access.instagram(db, account_id, request, manage=True)
    who = access.me(request)
    state = secrets.token_urlsafe(24)
    db.add(OAuthState(state=state, redirect_uri=cfg.redirect_uri, app_id=cfg.app_id, expected_account_id=account_id, owner=who.id, owner_name=who.name[:120],
                      return_to="/accounts" if return_to == "/accounts" else ""))
    return {"url": ig.authorize_url(state, cfg, cfg.redirect_uri), "redirect_uri": cfg.redirect_uri}


SETTINGS_PATH = "/settings/integrations/instagram"


@oauth_router.get("/instagram/callback")
def callback(code: str | None = None, state: str | None = None, error: str | None = None,
             error_description: str | None = None, error_code: str | None = None, error_message: str | None = None,
             db: Session = Depends(get_db, scope="function")):
    cfg = resolve(db)
    web = web_base(cfg)

    def back(**q):
        return RedirectResponse(f"{web}{(st.return_to if st else '') or SETTINGS_PATH}?{urlencode(q)}", status_code=303)
    st = db.get(OAuthState, state or "") if state else None
    created = (st.created_at.replace(tzinfo=timezone.utc) if st.created_at.tzinfo is None else st.created_at) if st else None
    if not st or st.used or st.platform != "instagram" or datetime.now(timezone.utc) - created > timedelta(minutes=15):
        return back(error="Login session expired or invalid (state check failed). Please start the connection again.")
    st.used = True  # single use, also when Meta reports an error
    if error or error_code:
        return back(error=error_description or error_message or error or f"Meta error {error_code}")
    if not code:
        return back(error="Meta returned no authorisation code.")
    redirect_uri = st.redirect_uri or cfg.redirect_uri
    if st.app_id and st.app_id != cfg.app_id:
        return back(error="The Meta App ID changed while you were signing in. Start the connection again.")
    profiles: list[dict] = []
    failed: list[str] = []
    try:
        with ig.http_client() as c:
            tok = ig.exchange_code(code, c, cfg, redirect_uri)
            igsvc.mark_secret_verified(db, cfg)  # Meta accepted this App ID + Secret in a real exchange
            try:
                info = ig.token_info(tok["access_token"], c, cfg)
            except ig.IGError:  # informational only: permissions then show as "not checked" until Test connection
                info = {"scopes": [], "expires_at": tok["expires_at"]}
            api = ig.InstagramClient(tok["access_token"], c, base=cfg.graph_base)
            for shared in api.assigned_accounts():
                try:
                    profiles.append({**shared, **api.profile(str(shared["id"])), "id": str(shared["id"])})
                except ig.IGError as e:
                    failed.append(f"@{shared.get('username') or shared['id']}: {e}")
        token_enc = encrypt_token(tok["access_token"])
    except (ig.IGError, TokenCryptoError, KeyError) as e:
        return back(error=str(e))
    if not profiles:
        return back(error="; ".join(failed) or "No Instagram account was shared. Start again, choose your business portfolio and select the "
                    "Instagram account. It must be a Business or Creator account.")
    now = datetime.now(timezone.utc)
    saved: list[InstagramAccount] = []
    access.mirror_instagram(db)
    for me in profiles:  # one token covers every account the person shared
        acct = db.scalar(select(InstagramAccount).where(InstagramAccount.ig_user_id == me["id"]))
        other = db.scalar(select(SocialAccount).where(SocialAccount.ig_id == acct.id)) if acct else None
        if other and other.active and st.owner and other.owner not in ("", st.owner) and not other.shared:
            failed.append(f"@{me.get('username')}: it is already connected by another person here")
            continue
        if acct is None:
            acct = InstagramAccount(ig_user_id=me["id"], access_token_enc=token_enc)
            db.add(acct)
        acct.access_token_enc, acct.token_expires_at, acct.token_refreshed_at = token_enc, info["expires_at"], now
        igsvc.apply_profile(acct, me)
        acct.scopes, acct.active, acct.app_id = info["scopes"], True, cfg.app_id
        acct.reauth_required, acct.last_error = False, ""
        acct.permission_checks = {}  # re-verified by the next Test connection
        db.flush()
        igsvc.clear_test_for(db, acct.id)
        saved.append(acct)
    if not saved:
        return back(error="; ".join(failed))
    igsvc.ensure_default(db)
    # from the Accounts page a new account is the person's own; from Settings it belongs to the team, as before
    if st.owner:
        from ..social import service

        service.claim_instagram(db, [a.id for a in saved], st.owner, st.owner_name, private=bool(st.return_to))
    names = ", @".join(a.username or a.ig_user_id for a in saved)
    q = {"connected": names}
    warnings = [f"Couldn't connect {f}" for f in failed]
    if st.expected_account_id and st.expected_account_id not in {a.id for a in saved}:
        expected = db.get(InstagramAccount, st.expected_account_id)
        who = expected.username if expected else "?"
        warnings.append(f"You shared @{names}, not @{who}. @{who} is unchanged; reauthorize it again and select that account.")
    if warnings:
        q["warning"] = " ".join(warnings)
    return back(**q)


def disconnect_account(db: Session, a: InstagramAccount) -> None:
    a.active, a.access_token_enc, a.is_default = False, "", False
    for pj in db.scalars(select(PublishJob).where(PublishJob.account_id == a.id, PublishJob.status.in_(
            [PublishStatus.scheduled.value, PublishStatus.retry_wait.value]))):
        pj.status = PublishStatus.cancelled.value
        pj.history = [*pj.history, {"t": datetime.now(timezone.utc).isoformat(), "event": "cancelled", "detail": "account disconnected"}]
    db.flush()
    igsvc.ensure_default(db)


@router.delete("/instagram/accounts/{account_id}")
def disconnect(account_id: int, request: Request, db: Session = Depends(get_db, scope="function")):
    a = access.instagram(db, account_id, request, manage=True)
    disconnect_account(db, a)
    return ser_acct(a)


@router.get("/instagram/accounts/{account_id}/limit")
def limit(account_id: int, request: Request, db: Session = Depends(get_db, scope="function")):
    a = access.instagram(db, account_id, request)
    if not a.active:
        raise HTTPException(409, "Account disconnected")
    try:
        with ig.http_client() as c:
            return ig.InstagramClient(decrypt_token(a.access_token_enc), c, base=resolve(db).graph_base).publishing_limit(a.ig_user_id)
    except (ig.IGError, TokenCryptoError) as e:
        raise HTTPException(502, str(e)) from e


# ------------------------------------------------------------------ publish jobs
@router.get("/publish-jobs")
def list_jobs(request: Request, status: str | None = None, db: Session = Depends(get_db, scope="function")):
    q = select(PublishJob).where(PublishJob.account_id.in_(access.instagram_ids(db, request))).order_by(PublishJob.scheduled_at.desc()).limit(300)
    if status:
        q = q.where(PublishJob.status.in_(status.split(",")))
    return [ser_pj(p, db.get(Reel, p.reel_id)) for p in db.scalars(q).all()]


@router.post("/publish-jobs/{job_id}/retry")
def retry(job_id: int, request: Request, db: Session = Depends(get_db, scope="function")):
    pj = _job(db, job_id, request)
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
def cancel(job_id: int, request: Request, db: Session = Depends(get_db, scope="function")):
    pj = _job(db, job_id, request)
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
def calendar(request: Request, month: str | None = None, db: Session = Depends(get_db, scope="function")):
    pol = scheduler.policy(db)
    zone = ZoneInfo(pol.timezone)
    today = datetime.now(zone).date()
    y, m = (int(x) for x in (month or f"{today:%Y-%m}").split("-"))
    first, last = date(y, m, 1), date(y, m, monthrange(y, m)[1])
    a = datetime.combine(first, time.min, zone).astimezone(timezone.utc)
    b = datetime.combine(last + timedelta(days=1), time.min, zone).astimezone(timezone.utc)
    jobs = db.scalars(select(PublishJob).where(PublishJob.account_id.in_(access.instagram_ids(db, request)), PublishJob.scheduled_at >= a, PublishJob.scheduled_at < b)).all()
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
def list_slots(db: Session = Depends(get_db, scope="function")):
    return [_slot(s, db) for s in db.scalars(select(ScheduleSlot).order_by(ScheduleSlot.weekday, ScheduleSlot.time_local)).all()]


class SlotIn(BaseModel):
    weekday: int = Field(ge=0, le=6)
    time_local: str = Field(pattern=r"^\d{2}:\d{2}$")
    series_id: int | None = None
    account_id: int | None = None
    enabled: bool = True


@router.post("/slots")
def create_slot(body: SlotIn, request: Request, db: Session = Depends(get_db, scope="function")):
    if body.account_id is not None:
        access.instagram(db, body.account_id, request)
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
def patch_slot(slot_id: int, body: SlotPatch, request: Request, db: Session = Depends(get_db, scope="function")):
    if body.account_id is not None:
        access.instagram(db, body.account_id, request)
    sl = db.get(ScheduleSlot, slot_id) or _404()
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(sl, k, v)
    return _slot(sl, db)


@router.delete("/slots/{slot_id}")
def delete_slot(slot_id: int, db: Session = Depends(get_db, scope="function")):
    sl = db.get(ScheduleSlot, slot_id) or _404()
    db.delete(sl)
    return {"deleted": slot_id}


def _job(db: Session, job_id: int, request: Request) -> PublishJob:
    pj = db.get(PublishJob, job_id)
    if pj is None or pj.account_id not in access.instagram_ids(db, request):
        _404()
    return pj


def _404():
    raise HTTPException(404, "Not found")
