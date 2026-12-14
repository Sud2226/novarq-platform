"""NOVARQ DataForge API. Run: uvicorn app.main:app --port 8000"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import services  # noqa: F401  (registers job handlers)
from .api import consolidation, datasets, ops
from .core import jobs
from .core.config import settings
from .core.db import init_db
from .engine.consolidate import ConsolidationError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    jobs.start()
    yield
    jobs.shutdown()


app = FastAPI(title="NOVARQ DataForge API", version="0.1.0", lifespan=lifespan,
              description="Connect. Transform. Validate. Reconcile. Interactive docs at /docs, OpenAPI at /openapi.json.")
app.add_middleware(GZipMiddleware, minimum_size=2048)
app.include_router(datasets.router)
app.include_router(consolidation.router)
app.include_router(ops.router)


@app.exception_handler(ConsolidationError)
async def _cons_err(_: Request, e: ConsolidationError):
    return JSONResponse({"detail": str(e)}, status_code=400)


@app.get("/api/health")
def health():
    return {"status": "ok", "version": app.version}


dist = settings.frontend_dist
if dist.exists():
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        f = (dist / path).resolve()
        if path and f.is_file() and dist.resolve() in f.parents:
            return FileResponse(f)
        return FileResponse(dist / "index.html")
