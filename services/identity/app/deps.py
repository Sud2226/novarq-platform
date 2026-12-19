from __future__ import annotations

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from . import sessions
from .config import get_settings
from .db import get_db
from .sessions import SessionView

UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


def client_ip(request: Request) -> str:
    # Only Caddy can reach this service, and it sets X-Real-IP to the browser's address.
    return request.headers.get("x-real-ip") or (request.client.host if request.client else "")


def session_token(request: Request) -> str | None:
    return request.cookies.get(get_settings().cookie_name)


def current_session(request: Request, db: Session = Depends(get_db)) -> SessionView:
    view = sessions.load(db, session_token(request))
    if view is None:
        raise HTTPException(401, "Not signed in")
    if request.method in UNSAFE:
        check_origin(request)
        if request.headers.get("x-csrf-token") != view.csrf_token:
            raise HTTPException(403, "Missing or invalid CSRF token")
    return view


def check_origin(request: Request) -> None:
    """Refuse cross-site form posts. Browsers send Origin on POST; a mismatch means another site sent it."""
    origin = request.headers.get("origin")
    if origin and origin.rstrip("/") not in get_settings().public_origins:
        raise HTTPException(403, "Cross-site request refused")


def ready_session(view: SessionView = Depends(current_session)) -> SessionView:
    """A session that has set its own password (required before anything but the password change)."""
    if view.must_change_password:
        raise HTTPException(403, "Change your password first")
    return view


def admin_session(view: SessionView = Depends(ready_session)) -> SessionView:
    if not view.is_admin:
        raise HTTPException(403, "Requires a platform administrator")
    return view
