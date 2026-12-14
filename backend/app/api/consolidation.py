from __future__ import annotations

import json

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core import jobs
from ..core.audit import audit
from ..core.context import Context, get_context
from ..core.db import get_db
from ..core.models import Template, TemplateVersion
from ..engine import consolidate as C
from ..engine.spec import ConsolidationSpec
from ..services import resolve_sheet_paths

router = APIRouter(prefix="/api", tags=["consolidation"])


class SpecIn(BaseModel):
    spec: dict
    rows: int = 100


def _spec(raw: dict) -> ConsolidationSpec:
    try:
        return ConsolidationSpec.model_validate(raw)
    except ValidationError as e:
        raise HTTPException(422, "; ".join(f"{'.'.join(map(str, er['loc']))}: {er['msg']}" for er in e.errors())) from e


@router.post("/consolidation/preview")
def preview(body: SpecIn, db: Session = Depends(get_db), ctx: Context = Depends(get_context)):
    spec = _spec(body.spec)
    try:
        paths, _ = resolve_sheet_paths(db, ctx.tenant_id, spec)
        return C.preview(spec, paths, min(max(body.rows, 1), 1000))
    except C.ConsolidationError as e:
        raise HTTPException(400, str(e)) from e


@router.post("/consolidation/columns")
def columns(body: SpecIn, db: Session = Depends(get_db), ctx: Context = Depends(get_context)):
    spec = _spec(body.spec)
    try:
        paths, _ = resolve_sheet_paths(db, ctx.tenant_id, spec)
        return {"columns": C.available_columns(spec, paths)}
    except C.ConsolidationError as e:
        raise HTTPException(400, str(e)) from e


class RunIn(BaseModel):
    spec: dict | None = None
    template_id: str | None = None
    name: str | None = None


@router.post("/consolidation/run")
def run(body: RunIn, db: Session = Depends(get_db), ctx: Context = Depends(get_context)):
    if body.template_id:
        t = _tpl(db, ctx, body.template_id)
        raw, name = (body.spec or t.config), body.name or t.name
    elif body.spec:
        raw, name = body.spec, body.name or "Ad-hoc consolidation"
    else:
        raise HTTPException(422, "Provide spec or template_id")
    spec = _spec(raw)
    try:
        resolve_sheet_paths(db, ctx.tenant_id, spec)  # fail fast on missing sheets
    except C.ConsolidationError as e:
        raise HTTPException(400, str(e)) from e
    j = jobs.enqueue(db, "consolidate", ctx.tenant_id, {"spec": spec.model_dump(), "name": name}, template_id=body.template_id, user_id=ctx.user_id)
    audit(db, ctx.tenant_id, "consolidation.started", "job", j.id, user_id=ctx.user_id, template_id=body.template_id)
    db.commit()
    return {"job_id": j.id}


# ------------------------------------------------------------------ templates
class TemplateIn(BaseModel):
    name: str
    description: str = ""
    config: dict
    change_note: str = ""


def tpl_out(t: Template) -> dict:
    return {"id": t.id, "name": t.name, "description": t.description, "version": t.version, "config": t.config,
            "file_name_pattern": t.config.get("output", {}).get("file_name_pattern", t.file_name_pattern),
            "output_format": t.config.get("output", {}).get("format", t.output_format), "status": t.status,
            "created_at": t.created_at.isoformat(), "updated_at": t.updated_at.isoformat()}


def _tpl(db: Session, ctx: Context, tid: str) -> Template:
    t = db.get(Template, tid)
    if t is None or t.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Template not found")
    return t


@router.get("/templates")
def list_templates(db: Session = Depends(get_db), ctx: Context = Depends(get_context)):
    return [tpl_out(t) for t in db.scalars(select(Template).where(Template.tenant_id == ctx.tenant_id).order_by(Template.updated_at.desc()))]


@router.post("/templates")
def create_template(body: TemplateIn, db: Session = Depends(get_db), ctx: Context = Depends(get_context)):
    spec = _spec(body.config)
    t = Template(tenant_id=ctx.tenant_id, name=body.name, description=body.description, config=spec.model_dump(),
                 file_name_pattern=spec.output.file_name_pattern, output_format=spec.output.format, created_by=ctx.user_id)
    db.add(t); db.flush()
    db.add(TemplateVersion(template_id=t.id, version=1, config=t.config, change_note=body.change_note or "Created", created_by=ctx.user_id))
    audit(db, ctx.tenant_id, "template.created", "template", t.id, user_id=ctx.user_id, name=t.name)
    db.commit()
    return tpl_out(t)


@router.get("/templates/{tid}")
def get_template(tid: str, db: Session = Depends(get_db), ctx: Context = Depends(get_context)):
    t = _tpl(db, ctx, tid)
    versions = db.scalars(select(TemplateVersion).where(TemplateVersion.template_id == tid).order_by(TemplateVersion.version.desc())).all()
    return {**tpl_out(t), "versions": [{"version": v.version, "change_note": v.change_note, "created_at": v.created_at.isoformat()} for v in versions]}


@router.put("/templates/{tid}")
def update_template(tid: str, body: TemplateIn, db: Session = Depends(get_db), ctx: Context = Depends(get_context)):
    t = _tpl(db, ctx, tid)
    spec = _spec(body.config)
    new_cfg = spec.model_dump()
    if new_cfg != t.config:
        t.version += 1
        db.add(TemplateVersion(template_id=t.id, version=t.version, config=new_cfg, change_note=body.change_note or "Updated", created_by=ctx.user_id))
    t.name, t.description, t.config = body.name, body.description, new_cfg
    t.file_name_pattern, t.output_format = spec.output.file_name_pattern, spec.output.format
    audit(db, ctx.tenant_id, "template.updated", "template", t.id, user_id=ctx.user_id, version=t.version)
    db.commit()
    return tpl_out(t)


@router.post("/templates/{tid}/duplicate")
def duplicate_template(tid: str, db: Session = Depends(get_db), ctx: Context = Depends(get_context)):
    t = _tpl(db, ctx, tid)
    return create_template(TemplateIn(name=f"{t.name} (copy)", description=t.description, config=t.config, change_note=f"Duplicated from {t.name} v{t.version}"), db, ctx)


@router.delete("/templates/{tid}")
def delete_template(tid: str, db: Session = Depends(get_db), ctx: Context = Depends(get_context)):
    t = _tpl(db, ctx, tid)
    db.delete(t)
    audit(db, ctx.tenant_id, "template.deleted", "template", tid, user_id=ctx.user_id, name=t.name)
    db.commit()
    return {"deleted": tid}


@router.get("/templates/{tid}/export")
def export_template(tid: str, db: Session = Depends(get_db), ctx: Context = Depends(get_context)):
    t = _tpl(db, ctx, tid)
    body = json.dumps({"novarq_template": 1, "name": t.name, "description": t.description, "version": t.version, "config": t.config}, indent=2)
    return Response(body, media_type="application/json", headers={"Content-Disposition": f'attachment; filename="{t.name}.novarq.json"'})


@router.post("/templates/import")
async def import_template(file: UploadFile = File(...), db: Session = Depends(get_db), ctx: Context = Depends(get_context)):
    try:
        data = json.loads(await file.read())
        assert data.get("novarq_template") == 1
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, "Not a NOVARQ template file") from e
    return create_template(TemplateIn(name=data["name"], description=data.get("description", ""), config=data["config"], change_note="Imported"), db, ctx)
