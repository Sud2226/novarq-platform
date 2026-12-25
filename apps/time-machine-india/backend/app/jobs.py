"""Job queue. Production: Celery workers on Redis. Dev (no REDIS_URL): in-process threads.

Every job is a DB row, so the UI can show status, logs and failures regardless of the backend.
"""
from __future__ import annotations

import logging
import threading
import time
import traceback
from datetime import datetime, timezone

from .config import get_settings
from .db import session_scope
from .models import Job

log = logging.getLogger("tm.jobs")
_HANDLERS: dict[str, callable] = {}


def handler(kind: str):
    def deco(fn):
        _HANDLERS[kind] = fn
        return fn
    return deco


def enqueue(kind: str, reel_id: int | None = None, **payload) -> int:
    with session_scope() as s:
        job = Job(kind=kind, reel_id=reel_id, payload=payload, status="queued")
        s.add(job)
        s.flush()
        job_id = job.id
    dispatch(job_id)
    return job_id


def dispatch(job_id: int) -> None:
    if get_settings().redis_url:
        from .worker import celery_app

        with session_scope() as s:
            kind = s.get(Job, job_id).kind
        # Renders are CPU-heavy and slow; keep them off the queue that publishes on time.
        celery_app.send_task("tm.run_job", args=[job_id], queue="render" if kind == "generate_reel" or kind.startswith(("trends_", "studio_")) else "default")
    else:
        threading.Thread(target=run_job, args=(job_id,), daemon=True, name=f"job-{job_id}").start()


def job_log(job_id: int | None, message: str) -> None:
    log.info("[job %s] %s", job_id, message)
    if job_id is None:
        return
    with session_scope() as s:
        job = s.get(Job, job_id)
        if job:
            job.log = [*job.log, {"t": datetime.now(timezone.utc).isoformat(), "msg": message}][-200:]


def run_job(job_id: int) -> None:
    _register_handlers()
    with session_scope() as s:
        job = s.get(Job, job_id)
        if job is None or job.status not in ("queued",):
            return
        job.status = "running"
        kind, payload, reel_id = job.kind, dict(job.payload), job.reel_id
    try:
        fn = _HANDLERS[kind]
        fn(job_id=job_id, reel_id=reel_id, **payload)
        status, err = "done", ""
    except Exception as e:  # noqa: BLE001 — recorded on the job row and surfaced in the UI
        log.exception("job %s failed", job_id)
        status, err = "failed", f"{type(e).__name__}: {e}\n{traceback.format_exc(limit=4)}"
    with session_scope() as s:
        job = s.get(Job, job_id)
        job.status, job.error = status, err
        job.finished_at = datetime.now(timezone.utc)


_registered = False


def _register_handlers() -> None:
    global _registered
    if _registered:
        return
    from .services import pipeline, publisher, insights  # noqa: F401  (decorators register handlers)
    from .social import jobs as _social_jobs  # noqa: F401
    from .studio import jobs as _studio_jobs  # noqa: F401
    from .trends import jobs as _trend_jobs  # noqa: F401

    _registered = True


# ---------------------------------------------------------------- dev scheduler
_ticker_started = False


def start_dev_ticker(interval_s: int = 30) -> None:
    """Without Celery beat, run the scheduler tick in a daemon thread (single API process only)."""
    global _ticker_started
    if _ticker_started or get_settings().redis_url:
        return
    _ticker_started = True

    def loop():
        from .services.scheduler import tick

        while True:
            try:
                tick()
            except Exception:  # noqa: BLE001
                log.exception("scheduler tick failed")
            time.sleep(interval_s)

    threading.Thread(target=loop, daemon=True, name="tm-ticker").start()
