"""FastAPI application entrypoint:  uvicorn app.main:app --reload"""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

from fastapi.exceptions import RequestValidationError
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select

from . import __version__, logsafe
from .config import get_settings
from .db import create_all, session_scope
from .jobs import start_dev_ticker
from .models import Series
from .routers import analytics, integrations, publishing, reels, research, series, system
from .security import require_api_token, rotate_secrets
from .storage import media_root
from .social.router import callback_router as social_callback, router as social_router
from .studio.router import public as studio_files, router as studio_router
from .trends.router import router as trends_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logsafe.install()


@asynccontextmanager
async def lifespan(_: FastAPI):
    create_all()
    logsafe.install()  # uvicorn has configured its handlers by now
    rotate_secrets()
    if os.getenv("SEED_ON_START", "1") == "1":
        with session_scope() as s:
            empty = (s.scalar(select(func.count(Series.id))) or 0) == 0
        if empty:
            from .seed.seed import seed

            seed()
    if os.getenv("DISABLE_DEV_TICKER") != "1":
        start_dev_ticker()
    yield


settings = get_settings()
def _validation_handler(request, exc):
    """Readable 422s that never echo submitted values back (a mistyped secret must not be shown again)."""
    from fastapi.responses import JSONResponse

    msgs = []
    for e in exc.errors():
        field = ".".join(str(x) for x in e.get("loc", []) if x not in ("body", "query", "path"))
        msgs.append(f"{field}: {e.get('msg', 'invalid value')}" if field else e.get("msg", "invalid value"))
    return JSONResponse({"detail": "; ".join(msgs) or "Invalid request"}, status_code=422)


app = FastAPI(title="Time Machine India — Reels Studio API", version=__version__, lifespan=lifespan)
app.add_exception_handler(RequestValidationError, _validation_handler)
app.add_middleware(CORSMiddleware, allow_origins=[settings.web_origin], allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])

guard = [Depends(require_api_token)]
for r in (system.router, research.router, series.router, reels.router, publishing.router, analytics.router,
          integrations.router, trends_router, studio_router, social_router):
    app.include_router(r, dependencies=guard)
app.include_router(publishing.oauth_router)
app.include_router(social_callback)  # checks the sign-in itself: a browser comes back here from Google or Meta
app.include_router(studio_files)  # signed, expiring links


class PublicMedia(StaticFiles):
    """Published media only: Instagram must be able to download it. Studio files need a signed link."""

    async def get_response(self, path: str, scope):
        if path.replace("\\", "/").lstrip("./").split("/", 1)[0] == "private":
            from starlette.exceptions import HTTPException

            raise HTTPException(404)
        return await super().get_response(path, scope)


app.mount("/media", PublicMedia(directory=str(media_root())), name="media")


@app.get("/api/health")
def health():
    return {"ok": True, "version": __version__}
