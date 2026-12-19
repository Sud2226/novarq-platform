# Copied from packages/platform-auth-py by scripts/sync-platform-auth.sh. Do not edit here.
"""Verify the short-lived pass the NOVARQ platform gateway attaches to every request it lets through.

Each app's adapter calls `verify_request_assertion(headers, app="insight")` (or `verify(token, app=...)`) and
gets back the platform user and that user's access level for this app. Nothing else from the request is
trusted: plain X-Platform-* headers are informational only.

The public keys come from the identity service's JWKS on the internal network and are cached. Copy this
folder into an app's backend, or install it with pip from the monorepo; it depends only on PyJWT[crypto]
and httpx.
"""
from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass, field

import httpx
import jwt
from jwt import PyJWK

__all__ = ["PlatformIdentity", "PlatformAuthError", "Verifier", "verify", "verify_request_assertion", "HEADER"]

HEADER = "x-platform-assertion"
LEVELS = ("read_only", "standard", "manager", "admin")


class PlatformAuthError(Exception):
    """The pass is missing, expired, forged, or meant for another app."""


@dataclass(frozen=True)
class PlatformIdentity:
    user_id: str
    username: str
    name: str
    email: str
    level: str               # read_only | standard | manager | admin
    platform_role: str
    features: dict = field(default_factory=dict)

    def at_least(self, level: str) -> bool:
        return LEVELS.index(self.level) >= LEVELS.index(level)


class Verifier:
    def __init__(self, jwks_url: str | None = None, *, issuer: str | None = None, jwks: dict | None = None,
                 cache_seconds: int = 300, leeway: int = 5) -> None:
        self.jwks_url = jwks_url or os.getenv("PLATFORM_JWKS_URL", "http://identity:8000/auth/jwks")
        self.issuer = issuer or os.getenv("PLATFORM_ISSUER", "novarq-platform")
        self.cache_seconds = cache_seconds
        self.leeway = leeway
        self._static = jwks
        self._keys: dict[str, PyJWK] = {}
        self._fetched_at = 0.0
        self._lock = threading.Lock()

    def _load(self, force: bool = False) -> dict[str, PyJWK]:
        with self._lock:
            fresh = time.monotonic() - self._fetched_at < self.cache_seconds
            if self._keys and fresh and not force:
                return self._keys
            data = self._static
            if data is None:
                r = httpx.get(self.jwks_url, timeout=3.0)
                r.raise_for_status()
                data = r.json()
            self._keys = {k["kid"]: PyJWK(k) for k in data.get("keys", []) if k.get("kid")}
            self._fetched_at = time.monotonic()
            return self._keys

    def _key_for(self, kid: str) -> PyJWK:
        keys = self._load()
        if kid not in keys:  # the platform may have rotated its key: refetch once
            keys = self._load(force=True)
        if kid not in keys:
            raise PlatformAuthError("Pass signed with an unknown key")
        return keys[kid]

    def verify(self, token: str | None, *, app: str) -> PlatformIdentity:
        if not token:
            raise PlatformAuthError("Missing platform pass")
        try:
            kid = jwt.get_unverified_header(token).get("kid", "")
            claims = jwt.decode(
                token, self._key_for(kid), algorithms=["EdDSA"], audience=f"novarq:{app}", issuer=self.issuer,
                leeway=self.leeway, options={"require": ["exp", "iat", "aud", "iss", "sub"]},
            )
        except PlatformAuthError:
            raise
        except (jwt.PyJWTError, httpx.HTTPError, ValueError) as e:
            raise PlatformAuthError(f"Invalid platform pass: {type(e).__name__}") from e
        if claims.get("role") not in LEVELS:
            raise PlatformAuthError("Pass carries no access level")
        return PlatformIdentity(
            user_id=claims["sub"], username=claims.get("username", ""), name=claims.get("name", ""),
            email=claims.get("email", ""), level=claims["role"], platform_role=claims.get("platform_role", ""),
            features=claims.get("features") or {},
        )


_default: Verifier | None = None


def _verifier() -> Verifier:
    global _default
    if _default is None:
        _default = Verifier()
    return _default


def verify(token: str | None, *, app: str) -> PlatformIdentity:
    return _verifier().verify(token, app=app)


def verify_request_assertion(headers, *, app: str) -> PlatformIdentity:
    """`headers` is any case-insensitive mapping, e.g. a FastAPI/Starlette `request.headers`."""
    return verify(headers.get(HEADER), app=app)
