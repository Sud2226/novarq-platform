"""Durable background job runner.

Jobs live in the `jobs` table, so state survives restarts. A small in-process thread pool executes
them (swap for Celery/RQ workers in a multi-node deployment: handlers are plain functions of
(job_id) and keep all state in the DB + object storage).

Recovery: on boot, jobs left in `running` (process died) are re-queued. Handlers record completed
stages in `job.checkpoint`, and every stage writes to a temp path and atomically renames, so a
retried job resumes after the last committed stage and never duplicates committed outputs.
"""
from __future__ import annotations

import logging
import threading
import traceback
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import select

from .config import settings
from .db import SessionLocal
from .models import Job, utcnow

log = logging.getLogger("novarq.jobs")

Handler = Callable[["JobContext"], dict]
_handlers: dict[str, Handler] = {}
_pool: ThreadPoolExecutor | None = None
_lock = threading.Lock()
_cancelled: set[str] = set()


class JobCancelled(Exception):
    pass


def handler(kind: str):
    def deco(fn: Handler) -> Handler:
        _handlers[kind] = fn
        return fn
    return deco


class JobContext:
    def __init__(self, job_id: str) -> None:
        self.job_id = job_id
        with SessionLocal() as db:
            j = db.get(Job, job_id)
            self.params = dict(j.params or {})
            self.tenant_id = j.tenant_id
            self.checkpoint = dict(j.checkpoint or {})
            self.attempt = j.attempts

    def progress(self, p: float, message: str = "") -> None:
        if self.job_id in _cancelled:
            raise JobCancelled()
        with SessionLocal() as db:
            j = db.get(Job, self.job_id)
            j.progress = round(max(0.0, min(1.0, p)), 4)
            if message:
                j.message = message
                j.logs = [*(j.logs or []), {"t": utcnow().isoformat(), "msg": message}][-200:]
            db.commit()

    def save_checkpoint(self, **stage) -> None:
        self.checkpoint.update(stage)
        with SessionLocal() as db:
            j = db.get(Job, self.job_id)
            j.checkpoint = dict(self.checkpoint)
            db.commit()


def start() -> None:
    global _pool
    with _lock:
        if _pool is None:
            _pool = ThreadPoolExecutor(max_workers=settings.worker_threads, thread_name_prefix="novarq-job")
    with SessionLocal() as db:
        stale = db.scalars(select(Job).where(Job.status.in_(["running", "queued"]))).all()
        for j in stale:
            if j.status == "running":
                j.logs = [*(j.logs or []), {"t": utcnow().isoformat(), "msg": "Recovered after restart; resuming from checkpoint"}]
            j.status = "queued"
        db.commit()
        ids = [j.id for j in stale]
    for jid in ids:
        _submit(jid)


def shutdown() -> None:
    global _pool
    if _pool:
        _pool.shutdown(wait=False, cancel_futures=True)
        _pool = None


def enqueue(db, kind: str, tenant_id: str, params: dict, template_id: str | None = None, user_id: str | None = None) -> Job:
    j = Job(kind=kind, tenant_id=tenant_id, params=params, template_id=template_id, created_by=user_id, status="queued", message="Queued")
    db.add(j)
    db.commit()
    _submit(j.id)
    return j


def retry(db, job: Job) -> Job:
    job.status = "queued"
    job.error = None
    job.message = "Retry queued (resumes from last checkpoint)"
    db.commit()
    _cancelled.discard(job.id)
    _submit(job.id)
    return job


def cancel(db, job: Job) -> None:
    _cancelled.add(job.id)
    if job.status == "queued":
        job.status = "cancelled"
        job.finished_at = utcnow()
        db.commit()


def _submit(job_id: str) -> None:
    if _pool is None:  # tests / not started: run inline
        _execute(job_id)
    else:
        _pool.submit(_execute, job_id)


def run_inline(job_id: str) -> None:
    _execute(job_id)


def _execute(job_id: str) -> None:
    with SessionLocal() as db:
        j = db.get(Job, job_id)
        if j is None or j.status not in ("queued",):
            return
        if job_id in _cancelled:
            j.status = "cancelled"; j.finished_at = utcnow(); db.commit()
            return
        j.status = "running"
        j.attempts = (j.attempts or 0) + 1
        j.started_at = j.started_at or utcnow()
        kind = j.kind
        db.commit()
    fn = _handlers.get(kind)
    try:
        if fn is None:
            raise RuntimeError(f"No handler for job kind '{kind}'")
        ctx = JobContext(job_id)
        result = fn(ctx)
        with SessionLocal() as db:
            j = db.get(Job, job_id)
            j.status = "succeeded"
            j.progress = 1.0
            j.result = result or {}
            j.message = "Completed"
            j.finished_at = utcnow()
            db.commit()
    except JobCancelled:
        with SessionLocal() as db:
            j = db.get(Job, job_id)
            j.status = "cancelled"; j.message = "Cancelled by user"; j.finished_at = utcnow()
            db.commit()
    except Exception as e:  # noqa: BLE001
        log.exception("job %s failed", job_id)
        with SessionLocal() as db:
            j = db.get(Job, job_id)
            transient = isinstance(e, (OSError, TimeoutError)) and not isinstance(e, FileNotFoundError)
            if transient and j.attempts < settings.max_job_attempts:
                j.status = "queued"
                j.message = f"Transient error, retrying (attempt {j.attempts + 1}): {e}"
                db.commit()
                _submit(job_id)
                return
            j.status = "failed"
            j.error = f"{type(e).__name__}: {e}"
            j.message = str(e)[:500]
            j.logs = [*(j.logs or []), {"t": utcnow().isoformat(), "msg": "FAILED", "trace": traceback.format_exc()[-4000:]}]
            j.finished_at = utcnow()
            db.commit()
