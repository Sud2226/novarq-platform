"""Estimated and actual cost of paid calls. List prices in US dollars, December 2026; update PRICES when providers change theirs."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import session_scope
from ..services.providers import images, llm, tts, xai_video
from .models import AIUsage

PRICES = {  # provider:model -> price per unit
    "xai:grok-imagine-image": 0.02, "xai:grok-imagine-image-2.0": 0.04, "openai:gpt-image-2": 0.041,
    "xai:grok-imagine-video-1.5-lite": {"480p": 0.02, "720p": 0.03, "1080p": 0.14}, "xai:grok-imagine-video-1.5": {"480p": 0.08, "720p": 0.14, "1080p": 0.25},
}
CLIP_IMAGE_FEE, TEXT_CALL, VOICE_PER_1000 = 0.01, 0.02, 0.08


class BudgetReached(RuntimeError):
    pass


def image_price() -> float | None:
    return PRICES.get(images.engine_label())


def clip_price(seconds: int) -> float | None:
    p = PRICES.get(xai_video.engine_label())
    rate = p.get(get_settings().xai_video_resolution) if isinstance(p, dict) else None
    return round(rate * seconds + CLIP_IMAGE_FEE, 4) if rate else None


def voice_price(chars: int) -> float | None:
    return round(chars / 1000 * VOICE_PER_1000, 4) if tts.engine_label().startswith("elevenlabs") else None


def month_start() -> datetime:
    n = datetime.now(timezone.utc)
    return n.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def spent(db: Session, since: datetime, project_id: int | None = None) -> float:
    q = select(func.coalesce(func.sum(func.coalesce(AIUsage.actual_usd, AIUsage.estimated_usd, 0.0)), 0.0)).where(AIUsage.at >= since, AIUsage.status == "ok")
    return round(float(db.scalar(q.where(AIUsage.project_id == project_id) if project_id else q) or 0), 4)


def check_budget() -> None:
    limit = get_settings().studio_monthly_budget_usd
    if limit > 0:
        with session_scope() as db:
            used = spent(db, month_start())
        if used >= limit:
            raise BudgetReached(f"This month's AI budget of ${limit:.2f} is used up (${used:.2f}). Raise STUDIO_MONTHLY_BUDGET_USD on the server to continue.")


def record(kind: str, provider: str, project_id: int | None, user: str, *, units: float = 1, unit: str = "call", estimate: float | None = None, actual: float | None = None, error: str = "") -> None:
    with session_scope() as db:
        db.add(AIUsage(kind=kind, provider=provider, project_id=project_id, username=user, units=units, unit=unit, estimated_usd=0 if error else estimate, actual_usd=0 if error else actual,
                       status="failed" if error else "ok", message=error[:500]))


def summary(db: Session) -> dict:
    since, rows = month_start(), []
    for kind, provider, n, units, est, act, unit in db.execute(select(AIUsage.kind, AIUsage.provider, func.count(AIUsage.id), func.sum(AIUsage.units), func.sum(AIUsage.estimated_usd), func.sum(AIUsage.actual_usd), func.min(AIUsage.unit))
                                                         .where(AIUsage.at >= since, AIUsage.status == "ok").group_by(AIUsage.kind, AIUsage.provider)).all():
        rows.append({"kind": kind, "provider": provider, "calls": n, "units": units, "unit": unit, "estimated_usd": est, "reported_usd": act})
    failed = db.scalar(select(func.count(AIUsage.id)).where(AIUsage.at >= since, AIUsage.status == "failed")) or 0
    return {"since": since.isoformat(), "total_usd": spent(db, since), "budget_usd": get_settings().studio_monthly_budget_usd, "rows": rows, "failed_calls": failed,
            "recent_failures": [{"at": r.at.isoformat(), "kind": r.kind, "provider": r.provider, "message": r.message} for r in db.scalars(select(AIUsage).where(AIUsage.status == "failed").order_by(AIUsage.id.desc()).limit(5)).all()],
            "note": "'Reported' is what the provider said a call cost. Where it doesn't say, the list price is used. Failed calls count as free here; compare with your provider's bill, as some charge for refused requests."}


__all__ = ["llm"]
