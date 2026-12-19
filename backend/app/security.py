"""API auth + encryption of OAuth tokens at rest (Instagram passwords are never handled at all)."""
from __future__ import annotations

import base64
import hashlib
import hmac

from cryptography.fernet import Fernet, InvalidToken
from fastapi import Header, HTTPException, Query

from .config import get_settings


class TokenCryptoError(RuntimeError):
    pass


def _fernet() -> Fernet:
    secret = get_settings().app_secret_key
    if not secret:
        raise TokenCryptoError("APP_SECRET_KEY is not set; refusing to store access tokens unencrypted.")
    key = base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest())
    return Fernet(key)


def encrypt_token(token: str) -> str:
    return _fernet().encrypt(token.encode()).decode()


def decrypt_token(blob: str) -> str:
    try:
        return _fernet().decrypt(blob.encode()).decode()
    except InvalidToken as e:  # key rotated or tampered
        raise TokenCryptoError("Stored token cannot be decrypted (APP_SECRET_KEY changed?). Reconnect the account.") from e


def require_api_token(authorization: str | None = Header(default=None), token: str | None = Query(default=None)) -> None:
    """Bearer-token guard for the studio API. Disabled only when STUDIO_API_TOKEN is empty (dev)."""
    expected = get_settings().studio_api_token
    if not expected:
        if get_settings().is_production:
            raise HTTPException(500, "STUDIO_API_TOKEN must be set in production")
        return
    supplied = ""
    if authorization and authorization.lower().startswith("bearer "):
        supplied = authorization[7:].strip()
    elif token:
        supplied = token
    if not supplied or not hmac.compare_digest(supplied, expected):
        raise HTTPException(401, "Invalid or missing studio API token")
