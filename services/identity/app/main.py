"""NOVARQ platform identity service: uvicorn app.main:app"""
from __future__ import annotations

import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

from . import __version__
from .config import get_settings
from .db import engine
from .routers import admin, auth, gateway, me

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("identity")
settings = get_settings()

docs = None if settings.is_production else "/auth/docs"
app = FastAPI(title="NOVARQ Platform Identity", version=__version__, docs_url=docs,
              openapi_url=None if settings.is_production else "/auth/openapi.json", redoc_url=None)


@app.middleware("http")
async def harden(request: Request, call_next):
    rid = uuid.uuid4().hex[:12]
    try:
        response = await call_next(request)
    except Exception:
        log.exception("unhandled error rid=%s path=%s", rid, request.url.path)
        return JSONResponse({"detail": "Internal error", "request_id": rid}, status_code=500)
    response.headers.setdefault("Cache-Control", "no-store")
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Request-Id"] = rid
    return response


for r in (gateway.router, auth.router, me.router, admin.router):
    app.include_router(r)


@app.get("/auth/health", tags=["system"])
def health() -> dict:
    try:
        with engine().connect() as c:
            c.execute(text("select 1"))
        db = "ok"
    except Exception as e:  # noqa: BLE001
        db = f"error: {type(e).__name__}"
    return {"status": "ok" if db == "ok" else "degraded", "database": db, "version": __version__}
