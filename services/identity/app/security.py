"""Passwords, session tokens, and the Ed25519 key that signs per-app passes."""
from __future__ import annotations

import base64
import hashlib
import logging
import secrets
import time
import uuid
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .config import get_settings

log = logging.getLogger("identity.security")
_ph = PasswordHasher()  # Argon2id

# Passwords that are refused whatever their length (lower-cased comparison).
_BLOCKED = {
    "admin", "administrator", "password", "password123", "password1234", "passw0rd", "letmein",
    "qwerty", "qwertyuiop", "welcome", "welcome123", "changeme", "123456789012", "1234567890123",
    "adminadmin", "adminadminadmin", "novarq", "novarqnovarq", "novarq@2026", "demo1234",
}


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _ph.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


# A real hash to compare against when the username doesn't exist, so a missing user takes as long as a wrong password.
_DUMMY_HASH = _ph.hash(secrets.token_urlsafe(16))


def burn_time(password: str) -> None:
    verify_password(password, _DUMMY_HASH)


def password_problems(password: str, username: str = "") -> list[str]:
    s = get_settings()
    problems = []
    if len(password) < s.password_min_length:
        problems.append(f"Use at least {s.password_min_length} characters.")
    low = password.lower()
    if low in _BLOCKED or (username and low in {username.lower(), username.lower() * 2}):
        problems.append("That password is too easy to guess.")
    if len(set(password)) < 5:
        problems.append("Use more varied characters.")
    return problems


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def generate_password() -> str:
    """A random password for the first admin and for admin resets (shown once)."""
    return secrets.token_urlsafe(15)


# ---------------------------------------------------------------- signing keys


@dataclass(frozen=True)
class SigningKey:
    kid: str
    private: Ed25519PrivateKey | None
    public: Ed25519PublicKey


def _kid(public: Ed25519PublicKey) -> str:
    raw = public.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return hashlib.sha256(raw).hexdigest()[:16]


def _load_private(path: str) -> Ed25519PrivateKey:
    key = serialization.load_pem_private_key(Path(path).read_bytes(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise RuntimeError(f"{path} is not an Ed25519 private key")
    return key


@lru_cache
def signing_keys() -> tuple[SigningKey, ...]:
    """The current key first, then the previous one (verify-only) during a rotation."""
    s = get_settings()
    if s.signing_key_file:
        current = _load_private(s.signing_key_file)
    elif s.is_production:
        raise RuntimeError("SIGNING_KEY_FILE must be set in production")
    else:
        log.warning("SIGNING_KEY_FILE not set: using a throwaway key (development only)")
        current = Ed25519PrivateKey.generate()
    keys = [SigningKey(_kid(current.public_key()), current, current.public_key())]
    if s.signing_key_previous_file:
        prev = _load_private(s.signing_key_previous_file).public_key()
        keys.append(SigningKey(_kid(prev), None, prev))
    return tuple(keys)


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def jwks() -> dict:
    out = []
    for k in signing_keys():
        raw = k.public.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        out.append({"kty": "OKP", "crv": "Ed25519", "x": _b64url(raw), "kid": k.kid, "alg": "EdDSA", "use": "sig"})
    return {"keys": out}


def sign_assertion(*, app_slug: str, user, level: str, features: dict | None = None) -> str:
    """A short-lived pass for one app. Apps verify it with the JWKS; it is never accepted by another app."""
    s = get_settings()
    key = signing_keys()[0]
    now = int(time.time())
    claims = {
        "iss": s.issuer,
        "aud": f"novarq:{app_slug}",
        "sub": str(user.id),
        "iat": now,
        "nbf": now - 5,
        "exp": now + s.assertion_ttl_seconds,
        "jti": uuid.uuid4().hex,
        "username": user.username,
        "name": user.full_name or user.username,
        "email": user.email or "",
        "role": level,
        "platform_role": user.platform_role,
        "features": features or {},
    }
    return jwt.encode(claims, key.private, algorithm="EdDSA", headers={"kid": key.kid})
