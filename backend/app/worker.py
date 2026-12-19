"""Celery entrypoints.

    celery -A app.worker.celery_app worker -l info -Q render --concurrency 1     # video renders
    celery -A app.worker.celery_app worker -l info -Q default --concurrency 2    # publishing, scheduler, insights
    celery -A app.worker.celery_app beat -l info
"""
from __future__ import annotations

from celery import Celery
from celery.signals import after_setup_logger, after_setup_task_logger

from .config import get_settings
from .db import create_all

_s = get_settings()
celery_app = Celery("timemachine", broker=_s.redis_url or "memory://", backend=None)
celery_app.conf.update(
    task_acks_late=True,
    worker_prefetch_multiplier=1,  # renders are heavy; one at a time per worker process
    timezone="UTC",
    task_default_queue="default",
    task_routes={"tm.tick": {"queue": "default"}},
    beat_schedule={"tick-every-minute": {"task": "tm.tick", "schedule": 60.0}},
)


@after_setup_logger.connect
@after_setup_task_logger.connect
def _redact_logs(logger=None, **_):  # noqa: ANN001
    from . import logsafe

    logsafe.install()
    if logger is not None:
        for h in logger.handlers:
            h.addFilter(logsafe.RedactFilter())


@celery_app.task(name="tm.run_job")
def run_job_task(job_id: int) -> None:
    from .jobs import run_job

    create_all()
    run_job(job_id)


@celery_app.task(name="tm.tick")
def tick_task() -> None:
    from .services.scheduler import tick

    create_all()
    tick()
