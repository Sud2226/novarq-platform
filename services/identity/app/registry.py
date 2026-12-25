"""The applications and how the platform finds them. Inserted once; admins edit display fields afterwards."""
from __future__ import annotations

import threading
import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Application

DEFAULT_APPS = [
    {"slug": "leadpilot", "name": "LeadPilot AI", "path_prefix": "/leadpilot", "sort_order": 10,
     "description": "Sales CRM: leads, pipeline, follow-ups and an AI copilot with approvals.",
     "health_url": "http://leadpilot-api:8000/api/health"},
    {"slug": "insight", "name": "NOVARQ Insight", "path_prefix": "/insight", "sort_order": 20,
     "description": "Business intelligence: upload Excel or CSV, version datasets, build dashboards.",
     "health_url": "http://insight-app:8000/api/health"},
    {"slug": "dataforge", "name": "NOVARQ DataForge", "path_prefix": "/dataforge", "sort_order": 30,
     "description": "Data integration: consolidate, validate and reconcile files with reusable templates.",
     "health_url": "http://dataforge-app:8000/api/health"},
    {"slug": "workforce", "name": "NOVARQ AI Workforce", "path_prefix": "/workforce", "sort_order": 40,
     "description": "Digital employees: email, OCR, workflows, browser bots and approvals.",
     "health_url": "http://workforce-api:8000/api/health"},
    {"slug": "timemachine", "name": "Time Machine India", "path_prefix": "/timemachine", "sort_order": 50,
     "description": "Reels studio: research, script, render and publish nostalgia Reels to Instagram.",
     "health_url": "http://tm-api:8000/api/health"},
    {"slug": "agents", "name": "Agent Lab (POC)", "path_prefix": "/agents", "sort_order": 60,
     "description": "Proof-of-concept AI agents: email outreach, sales battle cards, SEO audit and a voice support agent.",
     "health_url": "http://agents-outreach:8501/agents/outreach/_stcore/health"},
]


def ensure_apps(db: Session) -> int:
    """Insert any missing default apps. Never overwrites what an admin has edited."""
    have = set(db.scalars(select(Application.slug)))
    added = 0
    for a in DEFAULT_APPS:
        if a["slug"] not in have:
            db.add(Application(**a))
            added += 1
    if added:
        db.commit()
        invalidate()
    return added


_apps: tuple[float, list[dict]] | None = None
_lock = threading.Lock()


def invalidate() -> None:
    global _apps
    with _lock:
        _apps = None


def all_apps(db: Session, ttl: float = 30.0) -> list[dict]:
    """Registry rows as plain dicts, cached briefly for the gateway check."""
    global _apps
    with _lock:
        if _apps and _apps[0] > time.monotonic():
            return _apps[1]
    rows = db.scalars(select(Application).order_by(Application.sort_order, Application.slug)).all()
    data = [{
        "slug": r.slug, "name": r.name, "path_prefix": r.path_prefix, "maintenance": r.maintenance,
        "maintenance_message": r.maintenance_message, "visible": r.visible, "features": r.features or {},
        "status": r.status,
    } for r in rows]
    with _lock:
        _apps = (time.monotonic() + ttl, data)
    return data


def app_for_path(db: Session, path: str) -> dict | None:
    """The app whose prefix owns this path, longest prefix first."""
    best = None
    for a in all_apps(db):
        p = a["path_prefix"].rstrip("/")
        if (path == p or path.startswith(p + "/")) and (best is None or len(p) > len(best["path_prefix"])):
            best = a
    return best
