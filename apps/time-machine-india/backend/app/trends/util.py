from __future__ import annotations

from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import session_scope
from .models import AuditLog, ResearchLog, TrendSettings

UA = "TimeMachineIndia-TrendResearch/1.0 (+https://novarq-ai.tech; editorial trend research)"


def now() -> datetime:
    return datetime.now(timezone.utc)


def utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def http_client() -> httpx.Client:  # patched in tests
    return httpx.Client(timeout=25, follow_redirects=True, headers={"User-Agent": UA})


def log(source: str, action: str, status: str, *, units: int = 0, items: int = 0, message: str = "", ms: int = 0) -> None:
    with session_scope() as s:
        s.add(ResearchLog(source=source, action=action[:60], status=status, units=units, items=items, message=message[:1000], duration_ms=ms))


def units_since(db: Session, source: str, since: datetime) -> int:
    return db.scalar(select(func.coalesce(func.sum(ResearchLog.units), 0)).where(ResearchLog.source == source, ResearchLog.at >= since)) or 0


def units_today(db: Session, source: str) -> int:
    return units_since(db, source, now() - timedelta(hours=24))


def audit(db: Session, actor: str, action: str, target: str = "", **detail) -> None:
    db.add(AuditLog(actor=actor[:120], action=action, target=str(target)[:160], detail=detail))


def settings_row(db: Session) -> TrendSettings:
    row = db.get(TrendSettings, 1)
    if row is None:
        row = TrendSettings(id=1)
        db.add(row)
        db.flush()
    return row
