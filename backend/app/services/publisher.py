"""Publishes one PublishJob to Instagram, with approval gate, quota checks, retries and history."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from .. import storage
from ..config import get_settings
from ..db import session_scope
from ..jobs import handler, job_log
from ..models import InstagramAccount, PublishingPolicy, PublishJob, PublishStatus, Reel, ReelStatus
from ..security import decrypt_token, encrypt_token
from . import instagram as ig
from .approvals import ApprovalRequired, require_approval
from .ig_integration import record_api_error

BACKOFF_MIN = [2, 10, 30, 60]


class PublishBlocked(RuntimeError):
    """Non-retryable precondition failure (approval, account, config)."""


def _hist(pj: PublishJob, event: str, detail: str = "") -> None:
    pj.history = [*pj.history, {"t": datetime.now(timezone.utc).isoformat(), "event": event, "detail": detail[:500]}]


def ensure_fresh_token(acct: InstagramAccount, client) -> str:
    token = decrypt_token(acct.access_token_enc)
    now = datetime.now(timezone.utc)
    exp = acct.token_expires_at.replace(tzinfo=timezone.utc) if acct.token_expires_at and acct.token_expires_at.tzinfo is None else acct.token_expires_at
    last = acct.token_refreshed_at.replace(tzinfo=timezone.utc) if acct.token_refreshed_at and acct.token_refreshed_at.tzinfo is None else acct.token_refreshed_at
    if exp and exp - now < timedelta(days=7) and (last is None or now - last > timedelta(hours=24)):
        fresh = ig.refresh_long_lived(token, client)
        acct.access_token_enc = encrypt_token(fresh["access_token"])
        acct.token_expires_at, acct.token_refreshed_at = fresh["expires_at"], now
        token = fresh["access_token"]
    if exp and exp < now:
        raise PublishBlocked("Instagram token expired. Reauthorize the account in Settings → Integrations → Instagram.")
    return token


@handler("publish")
def publish(job_id: int | None, reel_id: int, publish_job_id: int, **_) -> None:
    s_cfg = get_settings()
    client = ig.http_client()
    try:
        _publish(job_id, publish_job_id, s_cfg, client)
    finally:
        client.close()


def _publish(job_id, publish_job_id, s_cfg, client) -> None:
    with session_scope() as s:
        pj = s.get(PublishJob, publish_job_id)
        if pj.status not in (PublishStatus.publishing.value,):
            return  # not claimed by the scheduler / already handled
        reel, acct = s.get(Reel, pj.reel_id), s.get(InstagramAccount, pj.account_id)
        policy = s.get(PublishingPolicy, 1) or PublishingPolicy()
        pj.attempts += 1
        try:
            appr = require_approval(s, reel)
            if appr.id != pj.approval_id:
                raise PublishBlocked("The approval this post was scheduled with is no longer current.")
            if not acct or not acct.active:
                raise PublishBlocked("Instagram account is disconnected.")
            if acct.reauth_required:
                raise PublishBlocked(f"Meta no longer accepts the token for @{acct.username}. Reauthorize it in Settings → Integrations → Instagram.")
            since = datetime.now(timezone.utc) - timedelta(hours=24)
            done_24h = s.scalar(select(func.count(PublishJob.id)).where(
                PublishJob.account_id == acct.id, PublishJob.status == PublishStatus.published.value, PublishJob.published_at >= since))
            if done_24h >= s_cfg.instagram_daily_post_cap:
                raise ig.IGError("App-side 24h publishing cap reached", retryable=True)
            token = ensure_fresh_token(acct, client)
            api = ig.InstagramClient(token, client)
            limit = api.publishing_limit(acct.ig_user_id)
            if limit.get("quota_total") and limit.get("quota_usage") is not None and limit["quota_usage"] >= limit["quota_total"]:
                raise ig.IGError(f"Instagram quota reached ({limit['quota_usage']}/{limit['quota_total']})", retryable=True)
            created = pj.container_created_at.replace(tzinfo=timezone.utc) if pj.container_created_at and pj.container_created_at.tzinfo is None else pj.container_created_at
            if not pj.container_id or (created and datetime.now(timezone.utc) - created > timedelta(hours=23)):
                video_url = storage.public_url(reel.video_key)
                cover_url = storage.public_url(reel.cover_key) if reel.cover_key else None
                caption = (reel.caption.strip() + "\n\n" + " ".join(reel.hashtags or [])).strip()[:2200]
                pj.container_id = api.create_reel_container(acct.ig_user_id, video_url, caption, policy.share_to_feed,
                                                            cover_url, policy.mark_ai_generated)
                pj.container_created_at = datetime.now(timezone.utc)
                _hist(pj, "container_created", pj.container_id)
            s.commit()
            job_log(job_id, f"container {pj.container_id} waiting for processing")
            api.wait_for_container(pj.container_id, s_cfg.instagram_container_poll_seconds, s_cfg.instagram_container_timeout_seconds)
            pj.media_id = api.publish(acct.ig_user_id, pj.container_id)
            _hist(pj, "published", pj.media_id)
            try:
                pj.permalink = api.media(pj.media_id).get("permalink", "")
            except ig.IGError as e:  # published fine; permalink can be fetched later
                _hist(pj, "permalink_pending", str(e))
            pj.status, pj.published_at, pj.last_error = PublishStatus.published.value, datetime.now(timezone.utc), ""
            acct.last_error, acct.last_sync_at = "", datetime.now(timezone.utc)
            reel.status = ReelStatus.published.value
            job_log(job_id, f"published {pj.media_id} {pj.permalink}")
        except (ApprovalRequired, PublishBlocked, storage.StorageError) as e:
            pj.status, pj.last_error = PublishStatus.failed.value, str(e)
            _hist(pj, "blocked", str(e))
        except ig.IGError as e:
            pj.last_error = str(e)
            if acct is not None and (ig.is_token_error(e) or ig.is_permission_error(e)):
                record_api_error(acct, e)  # surfaces as "Reauthorization required" in Settings
            if e.retryable and pj.attempts < s_cfg.publish_max_attempts:
                wait = BACKOFF_MIN[min(pj.attempts - 1, len(BACKOFF_MIN) - 1)] * (30 if e.subcode in ig.RATE_LIMIT_SUBCODES else 1)
                pj.status, pj.next_attempt_at = PublishStatus.retry_wait.value, datetime.now(timezone.utc) + timedelta(minutes=wait)
                _hist(pj, "retry_scheduled", f"{e} (in {wait} min)")
            else:
                pj.status = PublishStatus.failed.value
                if "EXPIRED" in str(e):
                    pj.container_id = ""
                _hist(pj, "failed", str(e))
