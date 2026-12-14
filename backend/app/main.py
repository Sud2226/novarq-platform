import logging
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from .config import get_settings
from .db import SessionLocal
from .routers import auth, dashboards, datasets, org, overview

log = logging.getLogger("novarq")
settings = get_settings()

def _seed_catalogs():
    from .models import Permission
    from .security import PERMISSIONS

    db = SessionLocal()
    try:
        overview.seed_connectors(db)
        for code, desc in PERMISSIONS.items():
            if not db.get(Permission, code):
                db.add(Permission(code=code, description=desc))
        db.commit()
    except Exception:  # noqa: BLE001 - DB may not be migrated yet
        log.warning("Startup seeding skipped (run migrations first)")
        db.rollback()
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_app):
    _seed_catalogs()
    yield


app = FastAPI(
    lifespan=lifespan,
    title="NOVARQ INSIGHT API",
    version="0.1.0",
    description="Connect Data. Discover Intelligence. Drive Decisions. — REST API for the NOVARQ INSIGHT BI platform.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)

_hits: dict[str, deque] = defaultdict(deque)


@app.middleware("http")
async def rate_limit(request: Request, call_next):
    """Simple in-process sliding-window rate limiter per client IP (swap for Redis when scaling out)."""
    if request.url.path.startswith("/api/"):
        key = request.client.host if request.client else "anon"
        now = time.monotonic()
        q = _hits[key]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= settings.rate_limit_per_minute:
            return JSONResponse({"detail": "Too many requests, slow down"}, status_code=429, headers={"Retry-After": "30"})
        q.append(now)
    return await call_next(request)


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("Unhandled error on %s", request.url.path)
    return JSONResponse({"detail": "Something went wrong on our side. The error was logged."}, status_code=500)


for r in (auth.router, org.router, datasets.router, dashboards.router, overview.router):
    app.include_router(r)


@app.get("/api/health", tags=["system"])
def health():
    return {"status": "ok", "app": settings.app_name}


# Serve the built frontend (single-container deployment) when present.
STATIC = Path(__file__).resolve().parent.parent / "static"
if STATIC.exists():

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        target = (STATIC / full_path).resolve()
        if full_path and target.is_file() and STATIC in target.parents:
            return FileResponse(target)
        return FileResponse(STATIC / "index.html")
