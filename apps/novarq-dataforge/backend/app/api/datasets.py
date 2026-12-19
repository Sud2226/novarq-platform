from __future__ import annotations

import hashlib
import re
from pathlib import Path

import duckdb
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core import jobs
from ..core.audit import audit
from ..core.config import settings
from ..core.context import Context, get_context
from ..core.db import get_db
from ..core.models import Dataset, Job, Sheet
from ..core.storage import storage
from ..engine.ingest import IngestError, detect_type, extract_member, safe_zip_members
from ..engine.profiling import SOURCE_ROW

router = APIRouter(prefix="/api", tags=["datasets"])


def ds_out(d: Dataset, job_id: str | None = None) -> dict:
    return {
        "id": d.id, "name": d.name, "logical_name": d.logical_name, "version": d.version, "file_type": d.file_type,
        "size_bytes": d.size_bytes, "sha256": d.sha256, "status": d.status, "error": d.error, "source_kind": d.source_kind,
        "parent_id": d.parent_id, "created_at": d.created_at.isoformat() if d.created_at else None, "job_id": job_id,
        "sheets": [sheet_out(s) for s in d.sheets],
    }


def sheet_out(s: Sheet, with_columns: bool = True) -> dict:
    o = {"id": s.id, "dataset_id": s.dataset_id, "name": s.name, "position": s.position, "header_row": s.header_row,
         "row_count": s.row_count, "column_count": s.column_count}
    if with_columns:
        o["columns"] = s.columns
    return o


def _logical_name(filename: str) -> str:
    stem = Path(filename).stem
    stem = re.sub(r"[_\- ]?(v\d+|\d{8}(_\d{4,6})?|\(\d+\)|copy)$", "", stem, flags=re.I)
    return stem.strip() or Path(filename).stem


def _register(db: Session, ctx: Context, name: str, file_type: str, key: str, size: int, sha: str,
              parent_id: str | None = None, source_kind: str = "upload") -> Dataset:
    logical = _logical_name(name)
    prev = db.scalar(select(func.max(Dataset.version)).where(Dataset.tenant_id == ctx.tenant_id, Dataset.logical_name == logical))
    d = Dataset(tenant_id=ctx.tenant_id, name=name, logical_name=logical, version=(prev or 0) + 1, file_type=file_type,
                size_bytes=size, sha256=sha, storage_path=key, parent_id=parent_id, source_kind=source_kind,
                status="pending", uploaded_by=ctx.user_id)
    db.add(d)
    db.flush()
    return d


@router.post("/datasets/upload")
async def upload(files: list[UploadFile] = File(...), db: Session = Depends(get_db), ctx: Context = Depends(get_context)):
    created: list[tuple[Dataset, str | None]] = []
    errors = []
    limit = settings.max_upload_mb * 1024 * 1024
    for uf in files:
        name = Path(uf.filename or "upload").name
        try:
            ftype = detect_type(name)
        except IngestError as e:
            errors.append({"file": name, "error": str(e)})
            continue
        tmp = storage.ensure_parent(f"{ctx.tenant_id}/incoming/{hashlib.md5(name.encode()).hexdigest()}.part")
        h, size = hashlib.sha256(), 0
        with open(tmp, "wb") as out:
            while chunk := await uf.read(1 << 20):
                size += len(chunk)
                if size > limit:
                    break
                h.update(chunk)
                out.write(chunk)
        if size > limit:
            tmp.unlink(missing_ok=True)
            errors.append({"file": name, "error": f"File exceeds the {settings.max_upload_mb} MB upload limit"})
            continue
        sha = h.hexdigest()
        dup = db.scalar(select(Dataset).where(Dataset.tenant_id == ctx.tenant_id, Dataset.sha256 == sha, Dataset.status != "failed"))
        d = _register(db, ctx, name, ftype, "", size, sha)
        d.storage_path = f"{ctx.tenant_id}/datasets/{d.id}/source/{name}"
        storage.commit(tmp, d.storage_path)
        audit(db, ctx.tenant_id, "dataset.uploaded", "dataset", d.id, user_id=ctx.user_id, file=name, size=size,
              duplicate_of=dup.id if dup else None)
        if ftype == "zip":
            try:
                members = safe_zip_members(storage.path(d.storage_path), settings.max_zip_members, settings.max_zip_uncompressed_mb << 20)
            except Exception as e:  # noqa: BLE001
                d.status, d.error = "failed", str(e)
                created.append((d, None))
                continue
            d.status = "ready"
            created.append((d, None))
            for info in members:
                mname = Path(info.filename).name
                child = _register(db, ctx, mname, detect_type(mname), "", info.file_size, "", parent_id=d.id, source_kind="zip_member")
                child.storage_path = f"{ctx.tenant_id}/datasets/{child.id}/source/{mname}"
                p = extract_member(storage.path(d.storage_path), info, storage.ensure_parent(child.storage_path))
                child.sha256 = hashlib.sha256(p.read_bytes()).hexdigest()
                created.append((child, None))
        else:
            created.append((d, None))
    db.commit()
    out = []
    for d, _ in created:
        job_id = None
        if d.file_type != "zip" and d.status == "pending":
            job_id = jobs.enqueue(db, "ingest", ctx.tenant_id, {"dataset_id": d.id}, user_id=ctx.user_id).id
        db.refresh(d)
        out.append(ds_out(d, job_id))
    return {"datasets": out, "errors": errors}


@router.get("/datasets")
def list_datasets(db: Session = Depends(get_db), ctx: Context = Depends(get_context)):
    rows = db.scalars(select(Dataset).where(Dataset.tenant_id == ctx.tenant_id).order_by(Dataset.created_at.desc())).all()
    return [ds_out(d) for d in rows]


@router.get("/datasets/{dataset_id}")
def get_dataset(dataset_id: str, db: Session = Depends(get_db), ctx: Context = Depends(get_context)):
    return ds_out(_get_ds(db, ctx, dataset_id))


class ReprocessIn(BaseModel):
    separator: str | None = None
    header_rows: dict[str, int] | None = None  # sheet name -> 0-based header row


@router.post("/datasets/{dataset_id}/reprocess")
def reprocess(dataset_id: str, body: ReprocessIn, db: Session = Depends(get_db), ctx: Context = Depends(get_context)):
    d = _get_ds(db, ctx, dataset_id)
    if d.file_type == "zip":
        raise HTTPException(400, "Reprocess the files inside the ZIP individually")
    d.status = "pending"
    db.commit()
    j = jobs.enqueue(db, "ingest", ctx.tenant_id, {"dataset_id": d.id, **body.model_dump(exclude_none=True)}, user_id=ctx.user_id)
    return {"job_id": j.id}


@router.delete("/datasets/{dataset_id}")
def delete_dataset(dataset_id: str, db: Session = Depends(get_db), ctx: Context = Depends(get_context)):
    d = _get_ds(db, ctx, dataset_id)
    children = db.scalars(select(Dataset).where(Dataset.parent_id == d.id)).all()
    for c in [*children, d]:
        storage.delete_prefix(f"{ctx.tenant_id}/datasets/{c.id}")
        db.delete(c)
    audit(db, ctx.tenant_id, "dataset.deleted", "dataset", dataset_id, user_id=ctx.user_id, name=d.name)
    db.commit()
    return {"deleted": [c.id for c in [*children, d]]}


def _get_ds(db: Session, ctx: Context, dataset_id: str) -> Dataset:
    d = db.get(Dataset, dataset_id)
    if d is None or d.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Dataset not found")
    return d


def get_sheet(db: Session, ctx: Context, sheet_id: str) -> Sheet:
    s = db.get(Sheet, sheet_id)
    if s is None or s.dataset.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Sheet not found")
    return s


@router.get("/sheets")
def list_sheets(db: Session = Depends(get_db), ctx: Context = Depends(get_context)):
    rows = db.execute(select(Sheet, Dataset).join(Dataset).where(Dataset.tenant_id == ctx.tenant_id, Dataset.status == "ready")
                      .order_by(Dataset.created_at.desc(), Sheet.position)).all()
    return [{**sheet_out(s), "dataset_name": d.name, "dataset_version": d.version} for s, d in rows]


@router.get("/sheets/{sheet_id}")
def sheet_detail(sheet_id: str, db: Session = Depends(get_db), ctx: Context = Depends(get_context)):
    s = get_sheet(db, ctx, sheet_id)
    return {**sheet_out(s), "dataset_name": s.dataset.name}


def _q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


@router.get("/sheets/{sheet_id}/rows")
def sheet_rows(sheet_id: str, offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=5000),
               sort: str | None = None, desc: bool = False, search: str | None = None,
               db: Session = Depends(get_db), ctx: Context = Depends(get_context)):
    """Server-side paging/sorting/search with DuckDB directly over Parquet (predicate pushdown);
    the browser only ever receives one page."""
    s = get_sheet(db, ctx, sheet_id)
    path = str(storage.path(s.parquet_path))
    cols = [c["name"] for c in s.columns]
    where, params = "", [path]
    if search:
        where = "WHERE " + " OR ".join(f"CAST({_q(c)} AS VARCHAR) ILIKE ?" for c in cols)
        params += [f"%{search}%"] * len(cols)
    order = ""
    if sort:
        if sort not in cols and sort != SOURCE_ROW:
            raise HTTPException(400, f"Unknown column {sort}")
        order = f"ORDER BY {_q(sort)} {'DESC' if desc else 'ASC'} NULLS LAST"
    elif True:
        order = f"ORDER BY {_q(SOURCE_ROW)}"
    con = duckdb.connect()
    try:
        total = con.execute(f"SELECT count(*) FROM read_parquet(?) {where}", params).fetchone()[0]
        sel = ", ".join([_q(SOURCE_ROW)] + [_q(c) for c in cols])
        rel = con.execute(f"SELECT {sel} FROM read_parquet(?) {where} {order} LIMIT {limit} OFFSET {offset}", params)
        names = [d[0] for d in rel.description]
        data = [dict(zip(names, (v.isoformat() if hasattr(v, "isoformat") else (str(v) if v is not None and not isinstance(v, (int, float, str, bool)) else v) for v in row))) for row in rel.fetchall()]
    finally:
        con.close()
    return {"total": total, "offset": offset, "limit": limit, "columns": s.columns, "rows": data}


@router.get("/jobs/{job_id}/dataset")
def job_dataset(job_id: str, db: Session = Depends(get_db), ctx: Context = Depends(get_context)):
    j = db.get(Job, job_id)
    if j is None or j.tenant_id != ctx.tenant_id:
        raise HTTPException(404)
    return ds_out(_get_ds(db, ctx, j.params["dataset_id"]))
