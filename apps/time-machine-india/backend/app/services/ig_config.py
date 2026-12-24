"""Resolved Instagram integration config: database settings (admin UI) layered over environment variables.

Precedence (backward compatible):
  * App ID + App Secret come from the database only when BOTH are saved there; otherwise from
    INSTAGRAM_APP_ID / INSTAGRAM_APP_SECRET. They are never mixed across sources.
  * Login Configuration ID (Unified Login): database value if set, else INSTAGRAM_LOGIN_CONFIG_ID, but never
    the environment's ID with a database App ID (a configuration belongs to one Meta app).
  * API version: database value if set, else INSTAGRAM_API_VERSION.
  * Public base URL (for the OAuth redirect URI): database value if set, else API_PUBLIC_URL.
Nothing is ever written back to the environment or the server's .env file.
Every caller resolves per request/job, so changes apply to the API and all workers without a redeploy.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import parse_qs, urlsplit

from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import session_scope
from ..logsafe import register_secret
from ..models import IntegrationSetting
from ..security import TokenCryptoError, decrypt_token, encryption_ready

PROVIDER = "instagram"
CALLBACK_PATH = "/api/instagram/callback"
VERSION_RE = re.compile(r"^v\d{2,3}\.0$")
APP_ID_RE = re.compile(r"^\d{6,20}$")

# What each requested permission unlocks in this studio (shown in Settings → Integrations → Instagram).
SCOPES: list[dict] = [
    {"scope": "instagram_basic", "required": True,
     "purpose": "Read the connected professional account's profile (username, ID, picture, followers) and media. Required by every other call."},
    {"scope": "instagram_content_publish", "required": True,
     "purpose": "Create Reel containers, publish them and read the 24-hour publishing quota."},
    {"scope": "instagram_manage_insights", "required": False,
     "purpose": "Read views, reach, likes, shares and saves for published reels and account-level insights (Analytics)."},
]


CONFIG_ID_RE = re.compile(r"^\d{6,24}$")
LEGACY_GRAPH_HOST = "graph.instagram.com"  # Instagram Login host; Unified Login tokens don't work there


def _scope_names(raw: str) -> list[str]:
    """INSTAGRAM_SCOPES, with the old Instagram Login names mapped to their Unified Login equivalents."""
    return [x.strip().replace("instagram_business_", "instagram_") for x in raw.split(",") if x.strip()]


@dataclass(frozen=True)
class IGConfig:
    app_id: str
    app_secret: str = field(repr=False)
    source: str  # database | environment | none
    api_version: str
    public_base_url: str
    graph_host: str
    scopes: list[str]
    encryption_ready: bool
    config_id: str = ""
    secret_error: str = ""  # stored secret could not be decrypted
    env_credentials_present: bool = False
    db_credentials_present: bool = False

    @property
    def redirect_uri(self) -> str:
        return redirect_uri_for(self.public_base_url)

    @property
    def graph_base(self) -> str:
        return f"{self.graph_host.rstrip('/')}/{self.api_version}"

    @property
    def credentials_complete(self) -> bool:
        return bool(self.app_id and self.app_secret)

    @property
    def ready(self) -> bool:
        """Enough to start OAuth: credentials, a login configuration, and a key to encrypt the resulting tokens."""
        return self.credentials_complete and bool(self.config_id) and self.encryption_ready


def redirect_uri_for(base: str) -> str:
    return f"{base.rstrip('/')}{CALLBACK_PATH}"


def normalise_base_url(value: str) -> str:
    """Accept 'srv.example.com', 'https://srv.example.com/', or a full callback URL; return 'https://host[:port]'."""
    v = (value or "").strip()
    if not v:
        raise ValueError("Enter the studio's public domain, e.g. srv2290730.hstgr.cloud")
    if "://" not in v:
        v = "https://" + v
    parts = urlsplit(v)
    host = (parts.hostname or "").lower()
    if not host or " " in v:
        raise ValueError("That doesn't look like a domain name.")
    local = host in ("localhost", "127.0.0.1", "::1") or host.endswith(".localhost")
    if parts.scheme != "https" and not (local and parts.scheme == "http"):
        raise ValueError("Meta requires an https:// redirect URI (http is allowed only for localhost).")
    if parts.username or parts.password or parts.query or parts.fragment:
        raise ValueError("Use just the domain: no credentials, query string or fragment.")
    path = parts.path.rstrip("/")
    if path.endswith(CALLBACK_PATH):
        path = path[: -len(CALLBACK_PATH)]
    # On the NOVARQ platform the studio lives under a base path (APP_BASE_PATH, e.g. /timemachine);
    # that path, and only that one, is part of the base URL. Standalone installs keep "just the domain".
    base_path = get_settings().app_base_path.rstrip("/")
    if not path and base_path:
        path = base_path
    if path and path != base_path:
        raise ValueError(f"Use just the domain (the callback path {CALLBACK_PATH} is added automatically).")
    port = f":{parts.port}" if parts.port else ""
    return f"{parts.scheme}://{host}{port}{path}"


def parse_config_id(value: str) -> str:
    """Accept the Configuration ID itself or the whole Login URL copied from the App Dashboard."""
    v = (value or "").strip()
    if "config_id=" in v:
        v = (parse_qs(urlsplit(v).query).get("config_id") or [""])[0].strip()
    if v and not CONFIG_ID_RE.match(v):
        raise ValueError("The Configuration ID is a number. Paste it, or the whole Login URL, from "
                         "App Dashboard → Use cases → Customize → API setup with Unified login.")
    return v


def _row(db: Session) -> IntegrationSetting | None:
    return db.get(IntegrationSetting, PROVIDER)


def resolve(db: Session | None = None) -> IGConfig:
    if db is None:
        with session_scope() as s:
            return resolve(s)
    s = get_settings()
    row = _row(db)
    env_present = bool(s.instagram_app_id and s.instagram_app_secret)
    db_present = bool(row and row.app_id and row.app_secret_enc)
    secret_error, source = "", "none"
    if db_present:
        app_id, source = row.app_id, "database"
        try:
            app_secret = decrypt_token(row.app_secret_enc)
        except TokenCryptoError as e:
            app_secret, secret_error = "", str(e)
    elif s.instagram_app_id or s.instagram_app_secret:
        app_id, app_secret, source = s.instagram_app_id, s.instagram_app_secret, "environment"
    else:
        app_id, app_secret = "", ""
    register_secret(app_secret)
    return IGConfig(
        app_id=app_id, app_secret=app_secret, source=source,
        api_version=(row.api_version if row and row.api_version else s.instagram_api_version),
        public_base_url=(row.public_base_url if row and row.public_base_url else s.api_public_url.rstrip("/")),
        config_id=(row.config_id if row and row.config_id else "" if db_present else s.instagram_login_config_id),
        graph_host=("https://graph.facebook.com" if LEGACY_GRAPH_HOST in s.instagram_graph_host else s.instagram_graph_host),
        scopes=_scope_names(s.instagram_scopes),
        encryption_ready=encryption_ready(), secret_error=secret_error,
        env_credentials_present=env_present, db_credentials_present=db_present,
    )


def web_base(cfg: IGConfig) -> str:
    """Where the OAuth callback sends the browser back to.

    Production serves web + API on one origin, so an admin-set domain is also the web origin.
    Without one, WEB_ORIGIN keeps working for split local development (web :3000, API :8000).
    """
    s = get_settings()
    return cfg.public_base_url if cfg.public_base_url != s.api_public_url.rstrip("/") else s.web_origin.rstrip("/")


def mask(secret: str) -> str:
    if not secret:
        return ""
    return "•" * 8 + secret[-4:] if len(secret) >= 12 else "•" * 8
