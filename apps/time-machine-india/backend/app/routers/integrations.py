"""Settings → Integrations → Instagram. All routes require the studio admin token (see main.py)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import InstagramAccount
from ..services import ig_integration as svc, instagram as ig
from ..social import access
from ..services.ig_config import normalise_base_url, redirect_uri_for, resolve

router = APIRouter(prefix="/api/integrations/instagram", tags=["integrations"])


class ConfigIn(BaseModel):
    app_id: str | None = Field(default=None, max_length=40)
    app_secret: str | None = Field(default=None, max_length=4096)  # checked in save_config with a readable message  # omitted/empty = keep the stored secret
    config_id: str | None = Field(default=None, max_length=2000)  # the ID, or the whole Login URL
    api_version: str | None = Field(default=None, max_length=16)
    public_base_url: str | None = Field(default=None, max_length=300)
    clear_credentials: bool = False  # revert to INSTAGRAM_APP_ID / INSTAGRAM_APP_SECRET from the environment


@router.get("/config")
def get_config(db: Session = Depends(get_db, scope="function")):
    return svc.config_view(db)


@router.put("/config")
def put_config(body: ConfigIn, db: Session = Depends(get_db, scope="function")):
    try:
        return svc.save_config(db, **body.model_dump())
    except ValueError as e:  # ConfigError and URL validation
        raise HTTPException(422, str(e)) from e


@router.get("/redirect-uri")
def preview_redirect(domain: str):
    """Regenerate the callback URL for a domain the admin is typing (nothing is saved)."""
    try:
        base = normalise_base_url(domain)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    return {"public_base_url": base, "redirect_uri": redirect_uri_for(base)}


@router.post("/validate")
def validate(db: Session = Depends(get_db, scope="function")):
    try:
        with ig.http_client() as c:
            return svc.validate(db, c)
    except svc.ConfigError as e:
        raise HTTPException(409, str(e)) from e


@router.get("/status")
def status(request: Request, db: Session = Depends(get_db, scope="function")):
    cfg = resolve(db)
    accts = db.scalars(select(InstagramAccount).where(InstagramAccount.id.in_(access.instagram_ids(db, request))).order_by(InstagramAccount.is_default.desc(), InstagramAccount.id)).all()
    r = svc.row(db)
    return {**svc.overall_status(db, cfg), "accounts": [svc.account_view(db, a, cfg) for a in accts],
            "last_test": (r.last_test or None) if r else None}


class TestIn(BaseModel):
    account_id: int | None = None


@router.post("/test")
def test(request: Request, body: TestIn | None = None, db: Session = Depends(get_db, scope="function")):
    if body and body.account_id:
        access.instagram(db, body.account_id, request)
    with ig.http_client() as c:
        return svc.test_connection(db, c, body.account_id if body else None)


class AccountIn(BaseModel):
    account_id: int


@router.post("/disconnect")
def disconnect(body: AccountIn, request: Request, db: Session = Depends(get_db, scope="function")):
    from .publishing import disconnect_account

    a = access.instagram(db, body.account_id, request, manage=True)
    disconnect_account(db, a)
    return svc.account_view(db, a, resolve(db))


@router.post("/default")
def make_default(body: AccountIn, request: Request, db: Session = Depends(get_db, scope="function")):
    access.instagram(db, body.account_id, request, manage=True)
    try:
        a = svc.set_default(db, body.account_id)
    except svc.ConfigError as e:
        raise HTTPException(409, str(e)) from e
    return svc.account_view(db, a, resolve(db))
