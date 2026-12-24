"""Instagram integration administration: config view/save, credential validation, status, test connection.

Statuses are derived only from what Meta actually answered. Nothing here reports a permission as
granted, or the integration as working, unless a Meta response confirmed it.
"""
from __future__ import annotations

import re
import secrets
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import storage
from ..config import get_settings
from ..models import InstagramAccount, IntegrationSetting, PublishJob, PublishStatus
from ..security import TokenCryptoError, decrypt_token, encrypt_token
from . import instagram as ig
from .ig_config import (APP_ID_RE, PROVIDER, SCOPES, VERSION_RE, IGConfig, mask, normalise_base_url, parse_config_id,
                        redirect_uri_for, resolve)

STATUS_LABELS = {
    "not_configured": "Not configured",
    "configuration_incomplete": "Configuration incomplete",
    "credentials_saved": "Credentials saved",
    "validation_failed": "Validation failed",
    "awaiting_authorization": "Awaiting authorization",
    "connected": "Connected",
    "token_expired": "Token expired",
    "reauthorization_required": "Reauthorization required",
    "integration_error": "Integration error",
}


class ConfigError(ValueError):
    pass


def _utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def _iso(dt: datetime | None) -> str | None:
    dt = _utc(dt)
    return dt.isoformat() if dt else None


def row(db: Session, create: bool = False) -> IntegrationSetting | None:
    r = db.get(IntegrationSetting, PROVIDER)
    if r is None and create:
        r = IntegrationSetting(provider=PROVIDER)
        db.add(r)
        db.flush()
    return r


def _validation(r: IntegrationSetting | None, cfg: IGConfig) -> dict:
    """Validation results apply only to the App ID they were obtained for."""
    if not r or not cfg.app_id or r.validated_app_id != cfg.app_id:
        return {"status": "never", "message": "", "validated_at": None, "secret_verified_at": None}
    return {"status": r.validation_status, "message": r.validation_message, "validated_at": _iso(r.validated_at),
            "secret_verified_at": _iso(r.secret_verified_at)}


# ------------------------------------------------------------------ config
_TOKEN_PREFIXES = ("EAA", "IGAA", "IGQ", "IGAB")
_SECRET_RE = re.compile(r"^[0-9a-fA-F]{32}$")


def secret_problem(secret: str) -> None:
    """Meta app secrets are 32 hexadecimal characters. Catch the common mix-ups with a plain explanation."""
    if secret.startswith(_TOKEN_PREFIXES) or len(secret) > 64:
        raise ConfigError("That's an access token, not the App Secret. The App Secret is a 32-character code (0–9, a–f) in "
                          "App Dashboard → App settings → Basic → App secret (click Show). Access tokens aren't needed here: the studio gets its own token when you connect the account.")
    if not _SECRET_RE.match(secret):
        raise ConfigError("The App Secret is exactly 32 characters, using only 0–9 and a–f. "
                          "Copy it again from App settings → Basic → App secret (Show → copy).")


def config_view(db: Session) -> dict:
    cfg, r = resolve(db), row(db)
    s = get_settings()
    return {
        "source": cfg.source,
        "app_id": cfg.app_id,
        "app_secret_configured": bool(cfg.app_secret),
        "app_secret_masked": mask(cfg.app_secret),
        "secret_error": cfg.secret_error,
        "config_id": cfg.config_id,
        "api_version": cfg.api_version,
        "api_version_source": "database" if r and r.api_version else "environment",
        "public_base_url": cfg.public_base_url,
        "public_base_url_source": "database" if r and r.public_base_url else "environment",
        "redirect_uri": cfg.redirect_uri,
        "graph_host": cfg.graph_host,
        "scopes": [{**x, "requested": x["scope"] in cfg.scopes} for x in SCOPES],
        "encryption_ready": cfg.encryption_ready,
        "env_credentials_present": cfg.env_credentials_present,
        "db_credentials_present": cfg.db_credentials_present,
        "db_overrides_env": cfg.db_credentials_present and cfg.env_credentials_present,
        "env_app_id": s.instagram_app_id if cfg.env_credentials_present else "",
        "validation": _validation(r, cfg),
        "updated_at": _iso(r.updated_at) if r else None,
    }


def save_config(db: Session, *, app_id: str | None = None, app_secret: str | None = None, api_version: str | None = None,
                public_base_url: str | None = None, config_id: str | None = None, clear_credentials: bool = False) -> dict:
    r = row(db, create=True)
    before = resolve(db)
    if clear_credentials:
        r.app_id, r.app_secret_enc, r.config_id = "", "", ""
    if app_id is not None or app_secret:
        new_id = (app_id if app_id is not None else r.app_id).strip()
        if not APP_ID_RE.match(new_id):
            raise ConfigError("The App ID is a number (6–20 digits) from App Dashboard → App settings → Basic.")
        secret = (app_secret or "").strip()
        if not secret and not r.app_secret_enc:
            raise ConfigError("Enter the App Secret as well. Database credentials are used only as a complete pair.")
        if secret:
            secret_problem(secret)
            try:
                r.app_secret_enc = encrypt_token(secret)
            except TokenCryptoError as e:
                raise ConfigError(f"{e} Ask the server admin to set APP_SECRET_KEY in the server's .env, then retry.") from e
        if r.app_id and r.app_id != new_id:
            r.config_id = ""  # a login configuration belongs to one Meta app
        r.app_id = new_id
    if config_id is not None:
        r.config_id = parse_config_id(config_id)
    if api_version is not None:
        v = api_version.strip()
        if v and not VERSION_RE.match(v):
            raise ConfigError("API version looks like v26.0.")
        r.api_version = v
    if public_base_url is not None:
        r.public_base_url = normalise_base_url(public_base_url) if public_base_url.strip() else ""
    after = resolve(db)
    if (before.app_id, before.app_secret) != (after.app_id, after.app_secret):
        r.validation_status, r.validation_message, r.validated_at = "never", "", None
        r.validated_app_id, r.secret_verified_at = "", None
    r.updated_at = datetime.now(timezone.utc)
    db.flush()
    return config_view(db)


# ------------------------------------------------------------------ validation
def validate(db: Session, client: httpx.Client) -> dict:
    cfg = resolve(db)
    if cfg.secret_error:
        raise ConfigError(cfg.secret_error)
    if not cfg.credentials_complete:
        raise ConfigError("Save both the App ID and the App Secret first.")
    res = ig.probe_credentials(cfg, client)
    r = row(db, create=True)
    r.validated_app_id, r.validated_at = cfg.app_id, datetime.now(timezone.utc)
    r.validation_status = res["status"]
    r.validation_message = res["message"]
    if res["status"] == "verified":
        r.secret_verified_at = r.validated_at
    elif res["status"] == "rejected":
        r.secret_verified_at = None
    db.flush()
    return {"result": res, "validation": _validation(r, cfg)}


def clear_test_for(db: Session, account_id: int) -> None:
    """A fresh authorisation supersedes an earlier failed test of that account."""
    r = row(db)
    if r and (r.last_test or {}).get("account_id") == account_id:
        r.last_test, r.last_test_at = {}, None


def mark_secret_verified(db: Session, cfg: IGConfig) -> None:
    """Called after a real code→token exchange succeeded: Meta has now accepted this exact App ID + Secret."""
    r = row(db, create=True)
    now = datetime.now(timezone.utc)
    r.validated_app_id, r.validation_status, r.validated_at, r.secret_verified_at = cfg.app_id, "verified", now, now
    r.validation_message = "Meta accepted this App ID and App Secret in a real account connection."


# ------------------------------------------------------------------ accounts
def account_status(a: InstagramAccount, now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    if not a.active:
        return "disconnected"
    if a.reauth_required:
        return "reauthorization_required"
    exp = _utc(a.token_expires_at)
    if exp and exp <= now:
        return "token_expired"
    if a.last_error:
        return "error"
    return "connected"


def default_account(db: Session) -> InstagramAccount | None:
    accts = db.scalars(select(InstagramAccount).where(InstagramAccount.active.is_(True)).order_by(InstagramAccount.id)).all()
    return next((a for a in accts if a.is_default), accts[0] if accts else None)


def set_default(db: Session, account_id: int) -> InstagramAccount:
    a = db.get(InstagramAccount, account_id)
    if a is None or not a.active:
        raise ConfigError("Choose a connected account.")
    for other in db.scalars(select(InstagramAccount).where(InstagramAccount.is_default.is_(True))):
        other.is_default = False
    a.is_default = True
    db.flush()
    return a


def ensure_default(db: Session) -> None:
    if not db.scalar(select(InstagramAccount).where(InstagramAccount.active.is_(True), InstagramAccount.is_default.is_(True))):
        first = db.scalar(select(InstagramAccount).where(InstagramAccount.active.is_(True)).order_by(InstagramAccount.id))
        if first:
            first.is_default = True


def permission_view(a: InstagramAccount) -> list[dict]:
    """Per scope: verified (a live call succeeded) > granted (Meta listed it at login) > missing > unknown."""
    out = []
    granted = set(a.scopes or [])
    for sc in SCOPES:
        chk = (a.permission_checks or {}).get(sc["scope"], {})
        if chk.get("status") == "verified":
            st = "verified"
        elif chk.get("status") == "missing":
            st = "missing"
        elif sc["scope"] in granted:
            st = "granted"
        elif granted:
            st = "missing"  # Meta returned the granted list at login and this scope wasn't in it
        else:
            st = "unknown"
        out.append({"scope": sc["scope"], "status": st, "required": sc["required"], "detail": chk.get("detail", ""),
                    "checked_at": chk.get("checked_at")})
    return out


def account_view(db: Session, a: InstagramAccount, cfg: IGConfig | None = None) -> dict:
    last_pub = db.scalar(select(PublishJob).where(PublishJob.account_id == a.id, PublishJob.status == PublishStatus.published.value)
                         .order_by(PublishJob.published_at.desc()).limit(1))
    exp = _utc(a.token_expires_at)
    now = datetime.now(timezone.utc)
    return {
        "id": a.id, "ig_user_id": a.ig_user_id, "username": a.username, "name": a.name, "account_type": a.account_type,
        "profile_picture_url": a.profile_picture_url or None, "followers_count": a.followers_count, "media_count": a.media_count,
        "status": account_status(a, now), "active": a.active, "is_default": a.is_default,
        "token_expires_at": _iso(exp), "token_days_left": (exp - now).days if exp else None,
        "token_refreshed_at": _iso(a.token_refreshed_at), "connected_at": _iso(a.connected_at),
        "last_sync_at": _iso(a.last_sync_at), "last_error": a.last_error,
        "permissions": permission_view(a), "scopes": a.scopes,
        "app_mismatch": bool(cfg and a.app_id and cfg.app_id and a.app_id != cfg.app_id),
        "last_published": {"publish_job_id": last_pub.id, "permalink": last_pub.permalink, "published_at": _iso(last_pub.published_at)}
        if last_pub else None,
    }


def apply_profile(a: InstagramAccount, me: dict) -> None:
    a.username = me.get("username", a.username) or a.username
    a.name = me.get("name", a.name) or ""
    a.account_type = me.get("account_type", a.account_type) or ""
    a.profile_picture_url = me.get("profile_picture_url") or ""
    a.followers_count = me.get("followers_count", a.followers_count)
    a.media_count = me.get("media_count", a.media_count)
    a.last_sync_at = datetime.now(timezone.utc)


def record_api_error(a: InstagramAccount, e: ig.IGError) -> None:
    a.last_error = str(e)[:500]
    if ig.is_token_error(e):
        a.reauth_required = True


# ------------------------------------------------------------------ overall status
def overall_status(db: Session, cfg: IGConfig | None = None) -> dict:
    cfg = cfg or resolve(db)
    r = row(db)
    val = _validation(r, cfg)
    accounts = db.scalars(select(InstagramAccount).order_by(InstagramAccount.id)).all()
    active = [a for a in accounts if a.active]
    missing = []
    if not cfg.app_id:
        missing.append("App ID")
    if not cfg.app_secret:
        missing.append("App Secret")
    if not cfg.config_id:
        missing.append("Configuration ID (Unified Login)")
    if not cfg.encryption_ready:
        missing.append("APP_SECRET_KEY on the server")

    def out(key: str, detail: str, next_step: str) -> dict:
        return {"status": key, "label": STATUS_LABELS[key], "detail": detail, "next_step": next_step, "source": cfg.source,
                "validation": val, "accounts": len(active)}

    if cfg.secret_error:
        return out("integration_error", cfg.secret_error, "Re-enter the App Secret in step 3.")
    if not cfg.app_id and not cfg.app_secret:
        return out("not_configured", "No Meta app credentials are saved.", "Follow steps 1–3 to create the Meta app and enter its credentials.")
    if missing:
        return out("configuration_incomplete", "Missing: " + ", ".join(missing) + ".",
                   "Add the missing values." if cfg.encryption_ready else "The server's .env needs APP_SECRET_KEY (the installer sets it).")
    if val["status"] == "rejected":
        return out("validation_failed", val["message"], "Check the App ID and App Secret in step 3, then validate again.")
    if not active:
        if val["status"] in ("app_recognised", "verified"):
            return out("awaiting_authorization", "Credentials recognised by Meta. No Instagram account connected yet.",
                       "Register the redirect URI (step 6), then connect an account (step 7).")
        return out("credentials_saved", "Credentials saved but not yet checked with Meta.", "Click Validate (step 4).")
    primary = default_account(db)
    st = account_status(primary)
    who = f"@{primary.username or primary.ig_user_id}"
    if st == "reauthorization_required":
        return out("reauthorization_required", f"Meta no longer accepts the token for {who}: {primary.last_error}", f"Reauthorize {who}.")
    if st == "token_expired":
        return out("token_expired", f"The access token for {who} expired. Expired tokens can't be refreshed.", f"Reauthorize {who}.")
    test = (r.last_test if r else None) or {}
    if st == "error" or (test and not test.get("ok") and test.get("account_id") == primary.id):
        detail = primary.last_error or next((c["detail"] for c in test.get("checks", []) if c["status"] == "fail"), "The last test failed.")
        return out("integration_error", detail, "Fix the failing check, then run Test connection again.")
    return out("connected", f"{len(active)} account(s) connected. Default for publishing: {who}.",
               "Run Test connection to verify publishing permissions and media access.")


# ------------------------------------------------------------------ test connection
def _check(cid: str, label: str, status: str, detail: str) -> dict:
    return {"id": cid, "label": label, "status": status, "detail": detail}


def _media_check(client: httpx.Client) -> dict:
    s = get_settings()
    label = "Public video URL (Instagram downloads the reel from it)"
    if s.s3_bucket:
        try:
            url = storage.public_url("_healthcheck/probe.txt")
            return _check("media_url", label, "warn", f"S3 configured ({url.split('?')[0]}). Checked for real on the first publish.")
        except Exception as e:  # noqa: BLE001
            return _check("media_url", label, "fail", f"S3 presign failed: {e}")
    key = "_healthcheck/probe.txt"
    token = secrets.token_hex(8)
    try:
        storage.local_path(key).write_text(token)
        url = storage.public_url(key)
    except storage.StorageError as e:
        return _check("media_url", label, "fail", str(e))
    try:
        r = client.get(url, timeout=15)
        if r.status_code == 200 and r.text.strip() == token:
            return _check("media_url", label, "pass", f"{url.rsplit('/', 2)[0]}/… serves files over HTTPS.")
        return _check("media_url", label, "fail", f"{url} answered HTTP {r.status_code}. Instagram must be able to download rendered videos from it.")
    except httpx.HTTPError as e:
        return _check("media_url", label, "fail", f"Couldn't fetch {url}: {type(e).__name__}.")


def _domain_check(cfg: IGConfig, client: httpx.Client) -> dict:
    label = "Redirect URI domain serves this studio"
    url = f"{cfg.public_base_url}/api/health"
    try:
        r = client.get(url, timeout=10)
        ok = r.status_code == 200 and r.json().get("ok") is True
        if ok:
            return _check("domain", label, "pass", f"{cfg.public_base_url} reaches this API, so Meta can redirect back to {cfg.redirect_uri}.")
        if r.status_code == 401:
            # On the NOVARQ platform the health route sits behind sign-in; the OAuth callback is public and
            # answers a request without a login state by redirecting to this settings page.
            cb = client.get(cfg.redirect_uri, timeout=10, follow_redirects=False)
            if cb.status_code == 303 and "/settings/integrations/instagram" in cb.headers.get("location", ""):
                return _check("domain", label, "pass", f"{cfg.redirect_uri} reaches this API, so Meta can redirect back to it.")
        return _check("domain", label, "fail", f"{url} answered HTTP {r.status_code}. The redirect URI must point at this studio.")
    except (httpx.HTTPError, ValueError) as e:
        return _check("domain", label, "warn", f"Couldn't reach {url} from the server itself ({type(e).__name__}). "
                      "If the site opens in your browser this is usually harmless.")


def test_connection(db: Session, client: httpx.Client, account_id: int | None = None) -> dict:
    cfg = resolve(db)
    now = datetime.now(timezone.utc)
    checks: list[dict] = []
    if cfg.secret_error or not cfg.credentials_complete:
        checks.append(_check("credentials", "Meta app credentials", "fail", cfg.secret_error or "App ID and App Secret are not both configured."))
    else:
        probe = ig.probe_credentials(cfg, client)
        r = row(db, create=True)
        if probe["status"] == "rejected":
            r.validated_app_id, r.validation_status, r.validation_message, r.validated_at = cfg.app_id, "rejected", probe["message"], now
            r.secret_verified_at = None
            checks.append(_check("credentials", "Meta app credentials", "fail", probe["message"]))
        elif probe["status"] == "verified":
            checks.append(_check("credentials", "Meta app credentials", "pass", probe["message"]))
        else:
            checks.append(_check("credentials", "Meta app credentials", "warn", probe["message"]))
    checks.append(_check("encryption", "Encryption key for tokens and secrets (APP_SECRET_KEY)", "pass" if cfg.encryption_ready else "fail",
                         "Set on the server." if cfg.encryption_ready else "APP_SECRET_KEY is empty on the server."))
    checks.append(_domain_check(cfg, client))

    acct = db.get(InstagramAccount, account_id) if account_id else default_account(db)
    result = {"account_id": acct.id if acct else None, "account": None}
    if acct is None or not acct.active:
        checks.append(_check("account", "Connected Instagram account", "fail", "No connected account. Connect one in step 7."))
    else:
        perms = dict(acct.permission_checks or {})

        def perm(scope: str, status: str, detail: str) -> None:
            perms[scope] = {"status": status, "detail": detail, "checked_at": now.isoformat()}

        token = None
        exp = _utc(acct.token_expires_at)
        try:
            token = decrypt_token(acct.access_token_enc)
        except TokenCryptoError as e:
            checks.append(_check("token", "Access token", "fail", str(e)))
            acct.reauth_required, acct.last_error = True, str(e)
        if token and exp and exp <= now:
            checks.append(_check("token", "Access token", "fail", f"Expired {exp:%d %b %Y}. Reauthorize the account."))
            token = None
        if token:
            api = ig.InstagramClient(token, client, base=cfg.graph_base)
            try:
                shared = {str(x["id"]) for x in api.assigned_accounts()}
                if acct.ig_user_id not in shared:
                    detail = f"@{acct.username or acct.ig_user_id} is no longer shared with this app. Reauthorize and select it."
                    checks.append(_check("identity", "Token covers this account", "fail", detail))
                    acct.reauth_required, acct.last_error = True, detail
                else:
                    apply_profile(acct, api.profile(acct.ig_user_id))
                    left = (exp - now).days if exp else None
                    checks.append(_check("token", "Access token accepted by Meta", "pass",
                                         f"@{acct.username} ({acct.account_type or 'professional'})" + (f", expires in {left} days" if left is not None else ", no expiry date")))
                    perm("instagram_basic", "verified", "Profile read succeeded.")
                    acct.reauth_required, acct.last_error = False, ""
            except ig.IGError as e:
                record_api_error(acct, e)
                checks.append(_check("token", "Access token accepted by Meta", "fail",
                                     f"{e}" + (" Reauthorize the account." if ig.is_token_error(e) else "")))
                token = None
        if token and not acct.reauth_required:
            try:
                lim = api.publishing_limit(acct.ig_user_id)
                perm("instagram_content_publish", "verified", "Publishing-quota read succeeded.")
                checks.append(_check("perm_publish", "Publishing permission (instagram_content_publish)", "pass",
                                     f"Quota used in the last 24 h: {lim.get('quota_usage', '?')} of {lim.get('quota_total') or '?'}."))
            except ig.IGError as e:
                if ig.is_permission_error(e):
                    perm("instagram_content_publish", "missing", str(e))
                    checks.append(_check("perm_publish", "Publishing permission (instagram_content_publish)", "fail",
                                         f"{e} Reauthorize and allow content publishing."))
                else:
                    checks.append(_check("perm_publish", "Publishing permission (instagram_content_publish)", "warn", f"Couldn't check: {e}"))
            try:
                api.account_insights_probe(acct.ig_user_id)
                perm("instagram_manage_insights", "verified", "Account insights read succeeded.")
                checks.append(_check("perm_insights", "Insights permission (instagram_manage_insights)", "pass", "Analytics can read reel metrics."))
            except ig.IGError as e:
                if ig.is_permission_error(e):
                    perm("instagram_manage_insights", "missing", str(e))
                    checks.append(_check("perm_insights", "Insights permission (instagram_manage_insights)", "warn",
                                         f"{e} Publishing still works; Analytics won't have metrics."))
                else:
                    checks.append(_check("perm_insights", "Insights permission (instagram_manage_insights)", "warn", f"Couldn't check: {e}"))
        acct.permission_checks = perms
        result["account"] = account_view(db, acct, cfg)
    checks.append(_media_check(client))
    ok = not any(c["status"] == "fail" for c in checks)
    result.update({"ok": ok, "ran_at": now.isoformat(), "checks": checks,
                   "note": "These checks call Meta for real. The only end-to-end proof of publishing is a real post: the first approved reel confirms it."})
    r = row(db, create=True)
    r.last_test, r.last_test_at = {k: v for k, v in result.items() if k != "account"}, now
    db.flush()
    if acct is not None:
        result["account"] = account_view(db, acct, cfg)
    return result


def redirect_preview(base: str) -> str:
    return redirect_uri_for(normalise_base_url(base))
