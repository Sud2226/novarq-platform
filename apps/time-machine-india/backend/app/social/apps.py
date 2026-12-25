"""Developer-app settings for YouTube and Facebook. The admin screen wins over the server's environment."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from fastapi import Request
from sqlalchemy.orm import Session

from ..config import get_settings
from ..logsafe import register_secret
from ..security import TokenCryptoError, decrypt_token, encrypt_token, encryption_ready
from ..services.ig_config import parse_config_id, resolve
from .models import SocialApp


@dataclass(frozen=True)
class AppConfig:
    client_id: str
    secret: str = field(repr=False)
    config_id: str = ""
    source: str = "none"  # settings|server|instagram|none
    problem: str = ""


def base_url(request: Request | None = None) -> str:
    """The address the person is using. The platform's gateway only answers to its own domains, so its Host can be trusted."""
    s = get_settings()
    host = request.headers.get("host", "") if request else ""
    if s.platform_app and re.fullmatch(r"[A-Za-z0-9.-]+(:\d+)?", host):
        return f"https://{host}{s.app_base_path.rstrip('/')}"
    return s.api_public_url.rstrip("/")


def redirect_uri(platform: str, request: Request | None = None) -> str:
    """Behind the platform sign-in, so the person who comes back is known."""
    return f"{base_url(request)}/api/social/callback/{platform}"


def load(db: Session, platform: str) -> AppConfig:
    s, row = get_settings(), db.get(SocialApp, platform)
    if platform == "youtube":
        if row and row.client_id and row.secret_enc:
            try:
                secret = decrypt_token(row.secret_enc)
            except TokenCryptoError as e:
                return AppConfig(row.client_id, "", source="settings", problem=str(e))
            register_secret(secret)
            return AppConfig(row.client_id, secret, source="settings")
        register_secret(s.youtube_client_secret)
        return AppConfig(s.youtube_client_id, s.youtube_client_secret, source="server" if s.youtube_client_id and s.youtube_client_secret else "none")
    ig = resolve(db)  # Facebook Pages use the same Meta app as Instagram
    return AppConfig(ig.app_id, ig.app_secret, (row.config_id if row else "") or s.facebook_login_config_id, "instagram" if ig.credentials_complete else "none", ig.secret_error)


def missing(db: Session, platform: str) -> str:
    c = load(db, platform)
    if c.problem:
        return c.problem
    if not encryption_ready():
        return "Set APP_SECRET_KEY on the server first, so access can be stored encrypted."
    if not (c.client_id and c.secret):
        return "Add the Google client ID and secret first." if platform == "youtube" else "Set up the Meta app under Settings, Integrations, Instagram first. Facebook uses the same app."
    return ""


def save(db: Session, platform: str, who: str, client_id: str | None, secret: str | None, config_id: str | None) -> None:
    row = db.get(SocialApp, platform) or SocialApp(platform=platform)
    if platform == "youtube":
        cid = (client_id or "").strip() or row.client_id or ""
        if not re.fullmatch(r"[\w-]+\.apps\.googleusercontent\.com", cid):
            raise ValueError("The client ID ends in .apps.googleusercontent.com. Copy it from Google Cloud, Clients.")
        if cid != row.client_id and not secret:
            raise ValueError("Paste the client secret that belongs to this client ID")
        row.client_id = cid
        if secret:
            if not re.fullmatch(r"[\w-]{16,100}", secret.strip()):
                raise ValueError("That doesn't look like a Google client secret. It usually starts with GOCSPX-")
            row.secret_enc = encrypt_token(secret.strip())
    elif config_id is not None:
        row.config_id = parse_config_id(config_id)
    row.updated_by = who
    db.add(row)
    db.flush()


def view(db: Session, platform: str, request: Request) -> dict:
    c = load(db, platform)
    return {"platform": platform, "client_id": c.client_id, "has_secret": bool(c.secret), "config_id": c.config_id, "source": c.source, "redirect_uri": redirect_uri(platform, request), "missing": missing(db, platform)}
