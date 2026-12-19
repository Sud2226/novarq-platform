"""The check Caddy runs before every app request (forward_auth), and the public keys apps verify passes with."""
from __future__ import annotations

from datetime import timedelta
from urllib.parse import quote, urlsplit

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import registry, sessions
from ..config import get_settings
from ..db import get_db
from ..deps import session_token
from ..models import AppAccess, utcnow
from ..security import jwks, sign_assertion
from ..sessions import aware

router = APIRouter(prefix="/auth", tags=["gateway"])
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
# Apps with a read-only role of their own, which they enforce from the pass (Insight's Viewer can still run an
# export, which is a POST). For every other app the gateway itself lets read-only users send only reads.
APPS_WITH_OWN_READ_ONLY_ROLE = {"insight", "dataforge", "leadpilot", "workforce"}
NO_STORE = {"Cache-Control": "no-store"}


def _is_api(path_in_app: str, accept: str) -> bool:
    if path_in_app.startswith("/api/") or path_in_app == "/api":
        return True
    return "text/html" not in accept


def _deny(api: bool, status: int, message: str, page_location: str) -> Response:
    if api:
        return JSONResponse({"detail": message}, status_code=status, headers=NO_STORE)
    return RedirectResponse(page_location, status_code=302, headers=NO_STORE)


def _touch_access(db: Session, user_id, app_slug: str) -> None:
    s = get_settings()
    row = db.scalar(select(AppAccess).where(AppAccess.user_id == user_id, AppAccess.app_slug == app_slug))
    now = utcnow()
    if row is None:
        db.add(AppAccess(user_id=user_id, app_slug=app_slug, last_accessed_at=now, open_count=1))
    elif now - aware(row.last_accessed_at) > timedelta(seconds=s.access_touch_seconds):
        row.last_accessed_at = now
        row.open_count += 1
    else:
        return
    db.commit()


@router.get("/verify", include_in_schema=False)
def verify(request: Request, db: Session = Depends(get_db)) -> Response:
    uri = request.headers.get("x-forwarded-uri", "/")
    method = request.headers.get("x-forwarded-method", "GET").upper()
    path = urlsplit(uri).path or "/"
    app = registry.app_for_path(db, path)
    if app is None:
        return JSONResponse({"detail": "Not an application path"}, status_code=403, headers=NO_STORE)

    prefix = app["path_prefix"].rstrip("/")
    api = _is_api(path[len(prefix):], request.headers.get("accept", ""))
    view = sessions.load(db, session_token(request))
    if view is None:
        return _deny(api, 401, "Not signed in", f"/login?next={quote(uri, safe='')}")
    if view.must_change_password:
        return _deny(api, 403, "Change your password first", f"/account/password?next={quote(uri, safe='')}")

    level = view.level_for(app["slug"])
    if level is None:
        return _deny(api, 403, "You don't have access to this application", f"/?denied={app['slug']}")
    if app["maintenance"] and level != "admin":
        return _deny(api, 503, app["maintenance_message"] or "This application is under maintenance",
                     f"/?maintenance={app['slug']}")
    if level == "read_only" and method not in SAFE_METHODS and app["slug"] not in APPS_WITH_OWN_READ_ONLY_ROLE:
        return JSONResponse({"detail": "Read-only access"}, status_code=403, headers=NO_STORE)

    if not api and method == "GET":
        _touch_access(db, view.user_id, app["slug"])

    user = _UserClaims(view)
    token = sign_assertion(app_slug=app["slug"], user=user, level=level, features=app["features"])
    return Response(status_code=200, headers={
        **NO_STORE,
        "X-Platform-User": view.username,
        "X-Platform-User-Id": str(view.user_id),
        "X-Platform-App-Role": level,
        "X-Platform-Assertion": token,
    })


class _UserClaims:
    """The few user fields a pass carries, taken from the cached session (no extra query)."""

    def __init__(self, view: sessions.SessionView) -> None:
        self.id = view.user_id
        self.username = view.username
        self.full_name = view.full_name
        self.email = view.email
        self.platform_role = view.platform_role


@router.get("/jwks")
@router.get("/.well-known/jwks.json", include_in_schema=False)
def public_keys() -> JSONResponse:
    return JSONResponse(jwks(), headers={"Cache-Control": "public, max-age=300"})
