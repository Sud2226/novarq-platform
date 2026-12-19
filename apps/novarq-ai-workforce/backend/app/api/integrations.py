"""Integrations, credential vault, applications, API keys, LLM status."""
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.crypto import encrypt_str
from app.core.db import get_db
from app.core.deps import Principal, get_principal, require, get_owned
from app.core.permissions import PERMISSIONS
from app.core.security import new_api_key
from app.models import Integration, Credential, Application, ApiKey
from app.services import llm
from app.services.audit import audit_p

router = APIRouter(tags=["integrations"])

INTEGRATION_TYPES = {
    "imap": {"name": "IMAP mailbox (Gmail / Outlook / any)", "status": "available",
             "help": "Gmail: enable IMAP and create an App Password (Google Account > Security > App passwords), "
                     "host imap.gmail.com:993. Outlook/Microsoft 365: use an OAuth access token credential "
                     "(kind oauth_token, XOAUTH2) with host outlook.office365.com:993."},
    "smtp": {"name": "SMTP (outgoing email)", "status": "available",
             "help": "Host/port of your mail server (smtp.gmail.com:587 with an App Password, or "
                     "smtp.office365.com:587). Sending always goes through the email.send approval policy."},
    "gmail": {"name": "Gmail API (OAuth)", "status": "requires_oauth_app",
              "help": "Native Gmail API with OAuth consent requires a Google Cloud OAuth client (not bundled). "
                      "Use the IMAP integration with an App Password today."},
    "outlook": {"name": "Microsoft Graph (OAuth)", "status": "requires_oauth_app",
                "help": "Requires an Azure AD app registration (not bundled). Use IMAP with an OAuth token today."},
    "rest_api": {"name": "REST API", "status": "available",
                 "help": "Register the API's base URL as an Application so its domain is allow-listed, then use the "
                         "Call REST API node with a credential."},
    "webapp": {"name": "Web application (browser automation)", "status": "available",
               "help": "Register the application's URL and login credential; Playwright nodes only visit "
                       "allow-listed domains."},
}


# ---------------------------------------------------------------- credentials (vault)
class CredentialIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    kind: str = Field("password", pattern="^(password|api_key|oauth_token|basic)$")
    username: Optional[str] = None
    secret: str = Field(min_length=1, max_length=8000)


def cred_out(c: Credential) -> dict:
    return {"id": c.id, "name": c.name, "kind": c.kind, "username": c.username, "created_at": c.created_at,
            "last_used_at": c.last_used_at, "secret": "••••••••"}


@router.get("/credentials")
def list_credentials(p: Principal = Depends(require("integrations.manage")), db: Session = Depends(get_db)):
    return [cred_out(c) for c in db.scalars(select(Credential).where(Credential.org_id == p.org_id)
                                             .order_by(Credential.created_at.desc()))]


@router.post("/credentials", status_code=201)
def create_credential(data: CredentialIn, request: Request, p: Principal = Depends(require("integrations.manage")),
                      db: Session = Depends(get_db)):
    c = Credential(org_id=p.org_id, name=data.name, kind=data.kind, username=data.username,
                   encrypted_secret=encrypt_str(data.secret), created_by=p.user_id)
    db.add(c)
    db.flush()
    audit_p(db, p, "credential.created", "credential", c.id, {"name": c.name, "kind": c.kind}, request)
    db.commit()
    return cred_out(c)


@router.delete("/credentials/{cred_id}")
def delete_credential(cred_id: str, request: Request, p: Principal = Depends(require("integrations.manage")),
                      db: Session = Depends(get_db)):
    c = get_owned(db, Credential, cred_id, p.org_id, soft_delete=False)
    db.delete(c)
    audit_p(db, p, "credential.deleted", "credential", cred_id, None, request)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- integrations
class IntegrationIn(BaseModel):
    type: str
    name: str = Field(min_length=2, max_length=120)
    config: dict = {}
    credential_id: Optional[str] = None


def integ_out(i: Integration) -> dict:
    return {"id": i.id, "type": i.type, "name": i.name, "config": i.config, "credential_id": i.credential_id,
            "status": i.status, "status_message": i.status_message, "last_checked_at": i.last_checked_at,
            "last_synced_at": i.last_synced_at, "created_at": i.created_at}


@router.get("/integrations/types")
def integration_types(p: Principal = Depends(get_principal)):
    return [{"type": k, **v} for k, v in INTEGRATION_TYPES.items()]


@router.get("/integrations")
def list_integrations(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    return [integ_out(i) for i in db.scalars(select(Integration).where(Integration.org_id == p.org_id,
                                                                       Integration.deleted_at.is_(None)))]


@router.post("/integrations", status_code=201)
def create_integration(data: IntegrationIn, request: Request, p: Principal = Depends(require("integrations.manage")),
                       db: Session = Depends(get_db)):
    if data.type not in INTEGRATION_TYPES:
        raise HTTPException(422, "Unknown integration type")
    if data.credential_id:
        get_owned(db, Credential, data.credential_id, p.org_id, soft_delete=False)
    i = Integration(org_id=p.org_id, type=data.type, name=data.name, config=data.config,
                    credential_id=data.credential_id,
                    status="not_configured" if INTEGRATION_TYPES[data.type]["status"] != "available" else "pending_test")
    db.add(i)
    db.flush()
    audit_p(db, p, "integration.created", "integration", i.id, {"type": i.type}, request)
    db.commit()
    return integ_out(i)


@router.post("/integrations/{integ_id}/test")
def test_integration(integ_id: str, request: Request, p: Principal = Depends(require("integrations.manage")),
                     db: Session = Depends(get_db)):
    i = get_owned(db, Integration, integ_id, p.org_id)
    i.last_checked_at = datetime.now(timezone.utc)
    try:
        if i.type == "imap":
            from app.services.email_service import test_imap
            msg = test_imap(db, i)
        elif i.type == "smtp":
            import smtplib
            from app.core.crypto import decrypt_str
            cred = db.get(Credential, i.credential_id) if i.credential_id else None
            with smtplib.SMTP(i.config.get("host"), int(i.config.get("port", 587)), timeout=20) as s:
                s.starttls()
                if cred:
                    s.login(cred.username, decrypt_str(cred.encrypted_secret))
            msg = "SMTP login succeeded"
        elif i.type in ("gmail", "outlook"):
            raise RuntimeError(INTEGRATION_TYPES[i.type]["help"])
        else:
            msg = "Configuration saved"
        i.status, i.status_message = "connected", msg
    except Exception as e:  # noqa
        i.status, i.status_message = "error", str(e)[:500]
    audit_p(db, p, "integration.tested", "integration", i.id, {"status": i.status}, request)
    db.commit()
    return integ_out(i)


@router.delete("/integrations/{integ_id}")
def delete_integration(integ_id: str, request: Request, p: Principal = Depends(require("integrations.manage")),
                       db: Session = Depends(get_db)):
    i = get_owned(db, Integration, integ_id, p.org_id)
    i.deleted_at = datetime.now(timezone.utc)
    audit_p(db, p, "integration.deleted", "integration", i.id, None, request)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- applications
class AppIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    kind: str = Field("web", pattern="^(web|api|file|desktop)$")
    base_url: Optional[str] = None
    description: Optional[str] = None
    allowed_domains: list[str] = []
    credential_id: Optional[str] = None


def app_out(a: Application) -> dict:
    return {"id": a.id, "name": a.name, "kind": a.kind, "base_url": a.base_url, "description": a.description,
            "allowed_domains": a.allowed_domains, "credential_id": a.credential_id, "created_at": a.created_at}


@router.get("/applications")
def list_apps(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    return [app_out(a) for a in db.scalars(select(Application).where(Application.org_id == p.org_id,
                                                                     Application.deleted_at.is_(None)))]


@router.post("/applications", status_code=201)
def create_app(data: AppIn, request: Request, p: Principal = Depends(require("integrations.manage")),
               db: Session = Depends(get_db)):
    if data.base_url and urlparse(data.base_url).scheme not in ("http", "https"):
        raise HTTPException(422, "Base URL must be http(s)")
    if data.credential_id:
        get_owned(db, Credential, data.credential_id, p.org_id, soft_delete=False)
    a = Application(org_id=p.org_id, **data.model_dump())
    a.allowed_domains = [d.strip().lower() for d in data.allowed_domains if d.strip()]
    db.add(a)
    db.flush()
    audit_p(db, p, "application.created", "application", a.id, {"name": a.name}, request)
    db.commit()
    return app_out(a)


@router.delete("/applications/{app_id}")
def delete_app(app_id: str, request: Request, p: Principal = Depends(require("integrations.manage")),
               db: Session = Depends(get_db)):
    a = get_owned(db, Application, app_id, p.org_id)
    a.deleted_at = datetime.now(timezone.utc)
    audit_p(db, p, "application.deleted", "application", a.id, None, request)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- API keys
class ApiKeyIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    scopes: list[str] = ["workflows.read", "workflows.execute", "executions.read"]


@router.get("/api-keys")
def list_keys(p: Principal = Depends(require("integrations.manage")), db: Session = Depends(get_db)):
    return [{"id": k.id, "name": k.name, "prefix": k.prefix, "scopes": k.scopes, "created_at": k.created_at,
             "last_used_at": k.last_used_at, "revoked": k.revoked_at is not None}
            for k in db.scalars(select(ApiKey).where(ApiKey.org_id == p.org_id).order_by(ApiKey.created_at.desc()))]


@router.post("/api-keys", status_code=201)
def create_key(data: ApiKeyIn, request: Request, p: Principal = Depends(require("integrations.manage")),
               db: Session = Depends(get_db)):
    bad = [s for s in data.scopes if s not in PERMISSIONS or s in ("platform.admin", "users.manage", "billing.manage")]
    if bad:
        raise HTTPException(422, f"Scopes not allowed for API keys: {bad}")
    if not set(data.scopes) <= p.permissions:
        raise HTTPException(403, "You cannot grant scopes you do not have")
    raw, prefix, h = new_api_key()
    k = ApiKey(org_id=p.org_id, name=data.name, prefix=prefix, key_hash=h, scopes=data.scopes, created_by=p.user_id)
    db.add(k)
    db.flush()
    audit_p(db, p, "api_key.created", "api_key", k.id, {"name": k.name, "scopes": k.scopes}, request)
    db.commit()
    return {"id": k.id, "name": k.name, "key": raw, "prefix": prefix, "scopes": k.scopes}


@router.delete("/api-keys/{key_id}")
def revoke_key(key_id: str, request: Request, p: Principal = Depends(require("integrations.manage")),
               db: Session = Depends(get_db)):
    k = get_owned(db, ApiKey, key_id, p.org_id, soft_delete=False)
    k.revoked_at = datetime.now(timezone.utc)
    audit_p(db, p, "api_key.revoked", "api_key", k.id, None, request)
    db.commit()
    return {"ok": True}


@router.get("/system/llm")
def llm_status(p: Principal = Depends(get_principal)):
    return llm.provider_info()
