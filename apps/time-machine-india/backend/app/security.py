"""API auth + encryption of OAuth tokens at rest (Instagram passwords are never handled at all)."""
from __future__ import annotations

import base64
import hashlib
import hmac

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from fastapi import Header, HTTPException, Query, Request

from .config import get_settings

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
_platform_verifier = None


def platform_verifier():
    """The NOVARQ platform pass verifier (JWKS from the identity service), created on first use."""
    global _platform_verifier
    if _platform_verifier is None:
        from .platform_auth import Verifier

        s = get_settings()
        _platform_verifier = Verifier(s.platform_jwks_url, issuer=s.platform_issuer)
    return _platform_verifier


class TokenCryptoError(RuntimeError):
    pass


def _key(secret: str) -> Fernet:
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest()))


def _fernet() -> MultiFernet:
    """Encrypts with APP_SECRET_KEY; also decrypts with APP_SECRET_KEY_PREVIOUS during a key rotation.

    Rotation plan: move the old value to APP_SECRET_KEY_PREVIOUS, set a new APP_SECRET_KEY, restart.
    On start-up `rotate_secrets()` re-encrypts every stored token and app secret with the new key,
    after which APP_SECRET_KEY_PREVIOUS can be removed.
    """
    s = get_settings()
    if not s.app_secret_key:
        raise TokenCryptoError("APP_SECRET_KEY is not set; refusing to store access tokens or app secrets unencrypted.")
    keys = [_key(s.app_secret_key)] + ([_key(s.app_secret_key_previous)] if s.app_secret_key_previous else [])
    return MultiFernet(keys)


def encryption_ready() -> bool:
    return bool(get_settings().app_secret_key)


def encrypt_token(token: str) -> str:
    return _fernet().encrypt(token.encode()).decode()


def decrypt_token(blob: str) -> str:
    try:
        return _fernet().decrypt(blob.encode()).decode()
    except InvalidToken as e:  # key rotated or tampered
        raise TokenCryptoError("Stored secret cannot be decrypted (APP_SECRET_KEY changed?). Re-enter it or reconnect the account.") from e


def reencrypt(blob: str) -> str:
    """Re-encrypt a blob under the current primary key (no-op content-wise)."""
    return _fernet().rotate(blob.encode()).decode()


def require_api_token(request: Request, authorization: str | None = Header(default=None),
                      token: str | None = Query(default=None)) -> None:
    """On the NOVARQ platform (PLATFORM_APP set) a valid signed pass from the gateway is enough; the
    studio token still works for scripts, but only as a bearer header, never in the URL."""
    s = get_settings()
    if s.platform_app:
        assertion = request.headers.get("x-platform-assertion")
        if assertion:
            from .platform_auth import PlatformAuthError

            try:
                ident = platform_verifier().verify(assertion, app=s.platform_app)
            except PlatformAuthError:
                raise HTTPException(401, "Invalid platform sign-in. Sign in again.")
            if ident.level == "read_only" and request.method not in SAFE_METHODS:
                raise HTTPException(403, "You have read-only access to this studio")
            request.state.platform_user = ident
            return
        token = None  # never accept the studio token from the query string on the platform
    return _studio_token_check(authorization, token)


def _studio_token_check(authorization: str | None, token: str | None) -> None:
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


def rotate_secrets() -> int:
    """If APP_SECRET_KEY_PREVIOUS is set, re-encrypt every stored token/app secret under APP_SECRET_KEY."""
    s = get_settings()
    if not (s.app_secret_key and s.app_secret_key_previous):
        return 0
    from .db import session_scope
    from .models import InstagramAccount, IntegrationSetting

    n = 0
    with session_scope() as db:
        for a in db.query(InstagramAccount).filter(InstagramAccount.access_token_enc != "").all():
            try:
                a.access_token_enc, n = reencrypt(a.access_token_enc), n + 1
            except InvalidToken:
                pass  # encrypted with neither key: left as is; the account will need reconnecting
        for r in db.query(IntegrationSetting).filter(IntegrationSetting.app_secret_enc != "").all():
            try:
                r.app_secret_enc, n = reencrypt(r.app_secret_enc), n + 1
            except InvalidToken:
                pass
        from .social.models import SocialAccount, SocialApp

        for row, cols in [(x, ("token_enc", "refresh_enc")) for x in db.query(SocialAccount).all()] + [(x, ("secret_enc",)) for x in db.query(SocialApp).all()]:
            for col in cols:
                if getattr(row, col):
                    try:
                        setattr(row, col, reencrypt(getattr(row, col)))
                        n += 1
                    except InvalidToken:
                        pass
    return n
