"""Sign-in through the NOVARQ platform.

With NOVARQ_PLATFORM_APP set, the platform gateway checks the visitor's platform session before any request
reaches Insight, and attaches a 60-second signed pass for this app (the X-Platform-Assertion header). The web
app exchanges that pass for a normal Insight token at POST /api/auth/platform, and every later API request
must still carry a pass for the same person. Standalone installs leave the setting empty and ignore this.
"""
from __future__ import annotations

from fastapi import HTTPException, Request

from .config import get_settings
from .platform_auth import PlatformAuthError, PlatformIdentity, Verifier

_verifier: Verifier | None = None


def enabled() -> bool:
    return bool(get_settings().platform_app)


def verifier() -> Verifier:
    global _verifier
    if _verifier is None:
        s = get_settings()
        _verifier = Verifier(s.platform_jwks_url, issuer=s.platform_issuer)
    return _verifier


def identity(request: Request) -> PlatformIdentity:
    try:
        return verifier().verify(request.headers.get("x-platform-assertion"), app=get_settings().platform_app)
    except PlatformAuthError as e:
        raise HTTPException(401, "Sign in through the NOVARQ platform") from e


def role_for(ident: PlatformIdentity) -> str:
    """Platform access level -> Insight's own role (see docs: Roles and access)."""
    if ident.platform_role == "super_admin":
        return "Owner"
    return {"admin": "Admin", "manager": "Editor", "standard": "Editor", "read_only": "Viewer"}[ident.level]
