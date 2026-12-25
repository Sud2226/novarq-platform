"""Estimated and actual cost of paid calls. List prices in US dollars, December 2026; update PRICES when providers change theirs."""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import session_scope
from ..services.providers import images, llm, tts, xai_video
from .models import AIUsage

PRICES = {  # provider:model -> price per unit
    "xai:grok-imagine-image": 0.02, "xai:grok-imagine-image-2.0": 0.04, "openai:gpt-image-2": 0.041,
    "xai:grok-imagine-video-1.5-lite": {"480p": 0.02, "720p": 0.03, "1080p": 0.14}, "xai:grok-imagine-video-1.5": {"480p": 0.08, "720p": 0.14, "1080p": 0.25},
}
log = logging.getLogger("tm.usage")
AREAS = {"studio": "Content studio", "series": "Nostalgia series", "trends": "Trend intelligence", "social": "Social publishing"}
COMPANIES = {"xai": "xAI (Grok)", "elevenlabs": "ElevenLabs", "openai": "OpenAI", "anthropic": "Anthropic"}
COST = func.coalesce(AIUsage.actual_usd, AIUsage.estimated_usd)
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
    n = datetime.now(ZoneInfo(get_settings().timezone))
    return n.replace(day=1, hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)


def spent(db: Session, since: datetime, project_id: int | None = None, areas: tuple[str, ...] = ()) -> float:
    q = select(func.coalesce(func.sum(COST), 0.0)).where(AIUsage.at >= since)
    if areas:
        q = q.where(AIUsage.area.in_(areas))
    return round(float(db.scalar(q.where(AIUsage.project_id == project_id) if project_id else q) or 0), 4)


def check_budget() -> None:
    limit = get_settings().studio_monthly_budget_usd
    if limit > 0:
        with session_scope() as db:
            used = spent(db, month_start(), areas=("studio", "social"))
        if used >= limit:
            raise BudgetReached(f"This month's AI budget of ${limit:.2f} is used up (${used:.2f}). Raise STUDIO_MONTHLY_BUDGET_USD on the server to continue.")


def record(kind: str, provider: str, project_id: int | None, user: str, *, units: float = 1, unit: str = "call", estimate: float | None = None, actual: float | None = None, error: str = "", area: str = "studio") -> None:
    """Bookkeeping must never lose work that was already paid for, so trouble here is only logged."""
    try:
        with session_scope() as db:
            db.add(AIUsage(kind=kind, provider=provider, project_id=project_id, username=user, units=units, unit=unit, estimated_usd=0 if error else estimate, actual_usd=actual, status="failed" if error else "ok", message=error[:500], area=area))
    except Exception:  # noqa: BLE001
        log.exception("a paid call could not be recorded: %s %s", kind, provider)


def text(system: str, user: str, *, area: str, username: str = "", project_id: int | None = None, **kw) -> dict:
    """One request to the text provider, with its cost written down. The provider's own figure is used when it gives one."""
    engine = llm.engine_label()
    llm.take_cost()
    try:
        data = llm.complete_json(system, user, **kw)
    except llm.LLMUnavailable:
        raise  # nothing was sent
    except llm.LLMError as e:
        record("text", engine, project_id, username, actual=llm.take_cost(), error=str(e), area=area)
        raise
    record("text", engine, project_id, username, estimate=TEXT_CALL, actual=llm.take_cost(), area=area)
    return data


def _group(db: Session, *cols, where=()) -> list:
    return db.execute(select(*cols, func.count(AIUsage.id), func.sum(COST), func.sum(AIUsage.actual_usd), func.sum(case((COST.is_(None), 1), else_=0)), func.sum(case((AIUsage.status == "failed", 1), else_=0))).where(*where).group_by(*cols)).all()


def spending(db: Session, start: datetime | None = None, end: datetime | None = None) -> dict:
    """Everything the app has spent on outside services. The totals are for all time; the tables follow the chosen period."""
    zone = ZoneInfo(get_settings().timezone)
    month = month_start()
    local = month.astimezone(zone)
    last = (local.replace(year=local.year - 1, month=12) if local.month == 1 else local.replace(month=local.month - 1)).astimezone(timezone.utc)
    today = datetime.now(zone).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    where = [c for c in (AIUsage.at >= start if start else None, AIUsage.at < end if end else None) if c is not None]
    total = lambda *w: round(float(db.scalar(select(func.coalesce(func.sum(COST), 0.0)).where(*w)) or 0), 4)  # noqa: E731
    services, companies, areas, kinds = [], {}, {}, {}
    for provider, kind, area, n, usd, reported, unknown, failed in _group(db, AIUsage.provider, AIUsage.kind, AIUsage.area, where=where):
        company = provider.split(":", 1)[0]
        for box, key, label in ((companies, company, COMPANIES.get(company, company)), (areas, area, AREAS.get(area, area)), (kinds, kind, kind)):
            r = box.setdefault(key, {"key": key, "label": label, "calls": 0, "usd": 0.0, "reported_usd": 0.0, "unknown": 0, "failed": 0})
            r["calls"], r["usd"], r["reported_usd"], r["unknown"], r["failed"] = r["calls"] + n, r["usd"] + float(usd or 0), r["reported_usd"] + float(reported or 0), r["unknown"] + int(unknown or 0), r["failed"] + int(failed or 0)
    for provider, kind, unit, n, usd, reported, unknown, failed in _group(db, AIUsage.provider, AIUsage.kind, AIUsage.unit, where=where):
        units = db.scalar(select(func.sum(AIUsage.units)).where(AIUsage.provider == provider, AIUsage.kind == kind, AIUsage.unit == unit, AIUsage.status == "ok", *where))
        services.append({"provider": provider, "company": COMPANIES.get(provider.split(":", 1)[0], provider), "kind": kind, "unit": unit, "units": float(units or 0), "calls": n, "usd": float(usd or 0), "reported_usd": float(reported or 0), "unknown": int(unknown or 0), "failed": int(failed or 0)})
    months: dict[str, float] = {}
    for at, usd in db.execute(select(AIUsage.at, COST).where(COST.is_not(None))).all():
        key = f"{(at.replace(tzinfo=timezone.utc) if at.tzinfo is None else at).astimezone(zone):%Y-%m}"
        months[key] = months.get(key, 0) + float(usd)
    first = db.scalar(select(func.min(AIUsage.at)))
    order = lambda box: sorted(box.values() if isinstance(box, dict) else box, key=lambda r: -r["usd"])  # noqa: E731
    return {"total_usd": total(), "month_usd": total(AIUsage.at >= month), "last_month_usd": total(AIUsage.at >= last, AIUsage.at < month), "today_usd": total(AIUsage.at >= today), "period_usd": total(*where), "reported_usd": round(float(db.scalar(select(func.sum(AIUsage.actual_usd)).where(*where)) or 0), 4),
            "since": first.isoformat() if first else None, "unknown": sum(r["unknown"] for r in kinds.values()), "companies": order(companies), "areas": order(areas), "kinds": order(kinds), "services": order(services),
            "months": [{"month": k, "usd": round(v, 4)} for k, v in sorted(months.items())][-12:], "budget_usd": get_settings().studio_monthly_budget_usd, "budget_used_usd": spent(db, month, areas=("studio", "social"))}


def recent_failures(db: Session) -> list[dict]:
    return [{"at": r.at.isoformat(), "kind": r.kind, "provider": r.provider, "message": r.message} for r in db.scalars(select(AIUsage).where(AIUsage.status == "failed").order_by(AIUsage.id.desc()).limit(5)).all()]
