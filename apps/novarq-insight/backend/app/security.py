import base64
import hashlib
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from cryptography.fernet import Fernet

from .config import get_settings

ALGO = "HS256"

PERMISSIONS: dict[str, str] = {
    "org.manage": "Manage organisation settings, users and roles",
    "users.view": "View organisation members",
    "datasets.view": "View datasets and query data",
    "datasets.upload": "Upload files and create dataset versions",
    "datasets.delete": "Delete datasets",
    "dashboards.view": "View dashboards",
    "dashboards.edit": "Create and edit dashboards",
    "dashboards.delete": "Delete dashboards",
    "exports.run": "Export dashboards and datasets",
    "audit.view": "View audit logs",
}

SYSTEM_ROLES: dict[str, tuple[str, list[str]]] = {
    "Owner": ("Full control of the organisation", list(PERMISSIONS)),
    "Admin": ("Manage users, data and dashboards", list(PERMISSIONS)),
    "Editor": (
        "Upload data and build dashboards",
        ["users.view", "datasets.view", "datasets.upload", "dashboards.view", "dashboards.edit", "exports.run"],
    ),
    "Viewer": ("View dashboards and export", ["datasets.view", "dashboards.view", "exports.run"]),
}


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode()[:72], bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode()[:72], hashed.encode())
    except ValueError:
        return False


def create_access_token(user_id: str, org_id: str, token_version: int) -> str:
    s = get_settings()
    exp = datetime.now(timezone.utc) + timedelta(minutes=s.access_token_minutes)
    return jwt.encode({"sub": user_id, "org": org_id, "tv": token_version, "exp": exp}, s.secret_key, algorithm=ALGO)


def decode_token(token: str) -> dict:
    return jwt.decode(token, get_settings().secret_key, algorithms=[ALGO])


def _fernet() -> Fernet:
    key = hashlib.sha256(("fernet:" + get_settings().secret_key).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt_secret(value: str) -> str:
    """Encrypt connector credentials before storing them. Never store plaintext."""
    return _fernet().encrypt(value.encode()).decode()


def decrypt_secret(token: str) -> str:
    return _fernet().decrypt(token.encode()).decode()
