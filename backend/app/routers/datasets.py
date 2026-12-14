import io
import shutil
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import audit, require
from ..models import (
    CalculatedField,
    DataQualityResult,
    DataRefreshJob,
    Dataset,
    DatasetColumn,
    DatasetVersion,
    DataSource,
    Organization,
    Upload,
    User,
    Workspace,
)
from ..services import ingest, versioning
from ..services import query as qe

router = APIRouter(prefix="/api", tags=["datasets"])


# --------------------------------------------------------------------------- helpers
def _dataset(db: Session, user: User, dataset_id: str) -> Dataset:
    ds = db.get(Dataset, dataset_id)
    if not ds or ds.org_id != user.org_id:
        raise HTTPException(404, "Dataset not found")
    return ds


def _version(db: Session, ds: Dataset, version: int | None = None) -> DatasetVersion:
    v = version or ds.current_version
    dv = db.scalar(select(DatasetVersion).where(DatasetVersion.dataset_id == ds.id, DatasetVersion.version == v))
    if not dv:
        raise HTTPException(404, f"Version {v} not found")
    return dv


def dataset_out(ds: Dataset, detail: bool = False) -> dict:
    out = {
        "id": ds.id, "name": ds.name, "description": ds.description, "primary_key": ds.primary_key,
        "current_version": ds.current_version, "row_count": ds.row_count, "column_count": ds.column_count,
        "quality_score": ds.quality_score, "last_synced_at": ds.last_synced_at, "created_at": ds.created_at,
        "updated_at": ds.updated_at, "data_source_id": ds.data_source_id,
    }
    out["columns"] = [
        {"name": c.name, "data_type": c.data_type, "semantic_type": c.semantic_type, "is_primary_key": c.is_primary_key,
         "distinct": (c.stats or {}).get("distinct"), **({"stats": c.stats} if detail else {})}
        for c in ds.columns
    ]
    return out


def version_out(v: DatasetVersion, user_email: str | None = None) -> dict:
    return {
        "id": v.id, "version": v.version, "mode": v.mode, "row_count": v.row_count, "source_filename": v.source_filename,
        "sheet_name": v.sheet_name, "change_summary": v.change_summary, "created_at": v.created_at,
        "created_by": user_email, "schema": v.schema,
    }


def _sync_columns(db: Session, ds: Dataset, df: pd.DataFrame, schema: list[dict]) -> None:
    existing = {c.name: c for c in ds.columns}
    keep = set()
    for i, c in enumerate(schema):
        col = existing.get(c["name"])
        if not col:
            col = DatasetColumn(dataset_id=ds.id, name=c["name"], data_type=c["data_type"], semantic_type=c["semantic_type"])
            ds.columns.append(col)
        col.position = i
        col.data_type = c["data_type"]
        col.semantic_type = c.get("semantic_type") or col.semantic_type
        col.is_primary_key = c["name"] in (ds.primary_key or [])
        col.stats = ingest.column_stats(df[c["name"]], c["data_type"]) if c["name"] in df.columns else {}
        keep.add(c["name"])
    for name, col in existing.items():
        if name not in keep:
            ds.columns.remove(col)


def _schema_of(ds: Dataset) -> list[dict]:
    return [{"name": c.name, "data_type": c.data_type, "semantic_type": c.semantic_type} for c in ds.columns]


def _file_source(db: Session, user: User, filename: str) -> DataSource:
    src = DataSource(org_id=user.org_id, connector_key="file_upload", name=filename, config={"filename": filename},
                     created_by=user.id, workspace_id=_default_ws(db, user.org_id))
    db.add(src)
    db.flush()
    return src


def _default_ws(db: Session, org_id: str) -> str | None:
    return db.scalar(select(Workspace.id).where(Workspace.org_id == org_id, Workspace.is_default.is_(True)))


def _norm(s: str) -> str:
    return "".join(ch for ch in s.lower() if ch.isalnum())


def _match_datasets(db: Session, org_id: str, sheet: ingest.ParsedSheet, filename: str) -> list[dict]:
    cols = {_norm(p.name) for p in sheet.profiles}
    out = []
    stem = _norm(Path(filename).stem)
    for ds in db.scalars(select(Dataset).where(Dataset.org_id == org_id)).all():
        dcols = {_norm(c.name) for c in ds.columns}
        if not dcols:
            continue
        overlap = len(cols & dcols)
        score = overlap / max(len(cols), len(dcols))
        last_file = db.scalar(select(DatasetVersion.source_filename).where(DatasetVersion.dataset_id == ds.id).order_by(DatasetVersion.version.desc()).limit(1)) or ""
        name_hit = stem and (stem in _norm(ds.name) or _norm(ds.name) in stem or _norm(Path(last_file).stem)[:6] == stem[:6])
        if name_hit:
            score = min(1.0, score + 0.15)
        if score >= 0.5:
            out.append({
                "dataset_id": ds.id, "name": ds.name, "score": round(score, 2), "matched_columns": overlap,
                "primary_key": ds.primary_key, "suggested_mode": "merge" if ds.primary_key else "append",
                "current_version": ds.current_version, "row_count": ds.row_count,
                "unmatched_columns": sorted(p.name for p in sheet.profiles if _norm(p.name) not in dcols),
            })
    out.sort(key=lambda d: -d["score"])
    return out[:5]


# --------------------------------------------------------------------------- uploads
@router.post("/uploads", status_code=201)
async def upload_file(request: Request, file: UploadFile = File(...), user: User = Depends(require("datasets.upload")), db: Session = Depends(get_db)):
    settings = get_settings()
    filename = Path(file.filename or "upload").name
    up = Upload(org_id=user.org_id, user_id=user.id, filename=filename, file_path="", file_format="")
    db.add(up)
    db.flush()
    dest = versioning.upload_dir(user.org_id) / f"{up.id}{Path(filename).suffix.lower()[:8]}"
    size = 0
    with dest.open("wb") as fh:
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > settings.max_upload_mb * 1024 * 1024:
                fh.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(413, f"File exceeds the {settings.max_upload_mb} MB limit")
            fh.write(chunk)
    if size == 0:
        dest.unlink(missing_ok=True)
        raise HTTPException(400, "The file is empty")
    try:
        with dest.open("rb") as fh:
            fmt = ingest.detect_format(filename, fh.read(8))
        sheets = ingest.parse_file(dest, fmt)
    except ingest.IngestError as exc:
        dest.unlink(missing_ok=True)
        db.rollback()
        raise HTTPException(422, str(exc))
    analysis = {
        "format": fmt,
        "sheets": [
            {
                "name": s.name, "rows": int(len(s.df)), "header_row": s.header_row,
                "columns": [p.as_dict() for p in s.profiles], "preview": ingest.records(s.df),
                "quality": s.quality, "suggested_primary_key": s.suggested_key,
                "matches": _match_datasets(db, user.org_id, s, filename),
            }
            for s in sheets
        ],
    }
    up.file_path, up.file_format, up.size_bytes, up.analysis = str(dest), fmt, size, analysis
    audit(db, user, "upload.staged", "upload", up.id, {"filename": filename, "format": fmt, "size": size}, request)
    db.commit()
    return {"id": up.id, "filename": filename, "size_bytes": size, **analysis}


@router.get("/uploads/{upload_id}")
def get_upload(upload_id: str, user: User = Depends(require("datasets.upload")), db: Session = Depends(get_db)):
    up = db.get(Upload, upload_id)
    if not up or up.org_id != user.org_id:
        raise HTTPException(404, "Upload not found")
    return {"id": up.id, "filename": up.filename, "size_bytes": up.size_bytes, "status": up.status, **up.analysis}


class CommitIn(BaseModel):
    sheet: str | None = None
    mode: str = Field(pattern="^(create|append|merge|replace)$")
    dataset_id: str | None = None
    name: str | None = Field(default=None, max_length=200)
    description: str = ""
    primary_key: list[str] | None = None
    mapping: dict[str, str | None] | None = None  # source column -> target column (None = ignore)


def _load_sheet(up: Upload, sheet_name: str | None) -> tuple[ingest.ParsedSheet, pd.DataFrame]:
    raw = ingest.read_raw_sheets(Path(up.file_path), up.file_format)
    name = sheet_name or next(iter(raw))
    if name not in raw:
        raise HTTPException(400, f"Sheet '{name}' not found in file")
    parsed = ingest.parse_sheet(name, raw[name])
    body, _ = ingest.apply_header(raw[name])
    return parsed, body.reset_index(drop=True)


@router.post("/uploads/{upload_id}/commit")
def commit_upload(upload_id: str, body: CommitIn, request: Request, user: User = Depends(require("datasets.upload")), db: Session = Depends(get_db)):
    up = db.get(Upload, upload_id)
    if not up or up.org_id != user.org_id:
        raise HTTPException(404, "Upload not found")
    try:
        parsed, raw_body = _load_sheet(up, body.sheet)
    except ingest.IngestError as exc:
        raise HTTPException(422, str(exc))
    started = datetime.now(timezone.utc)
    org = db.get(Organization, user.org_id)

    if body.mode == "create":
        name = (body.name or Path(up.filename).stem).strip()
        if db.scalar(select(Dataset.id).where(Dataset.org_id == user.org_id, Dataset.name == name)):
            raise HTTPException(409, f"A dataset named '{name}' already exists. Choose another name or update it instead.")
        src = _file_source(db, user, up.filename)
        ds = Dataset(org_id=user.org_id, name=name, description=body.description, created_by=user.id,
                     data_source_id=src.id, workspace_id=src.workspace_id, primary_key=[])
        db.add(ds)
        db.flush()
        incoming = parsed.df
        if body.mapping:
            keep = {s: d for s, d in body.mapping.items() if d}
            incoming = incoming[[c for c in incoming.columns if c in keep]].rename(columns=keep)
            schema = [{**p.as_dict(), "name": keep[p.name]} for p in parsed.profiles if p.name in keep]
        else:
            schema = [p.as_dict() for p in parsed.profiles]
        schema = [{"name": c["name"], "data_type": c["data_type"], "semantic_type": c["semantic_type"]} for c in schema]
        invalid = {p.name: p.invalid for p in parsed.profiles}
        new_cols: list[str] = []
        old_df = None
        pk = body.primary_key if body.primary_key is not None else parsed.suggested_key
    else:
        if not body.dataset_id:
            raise HTTPException(400, "dataset_id is required to update an existing dataset")
        ds = _dataset(db, user, body.dataset_id)
        target_schema = _schema_of(ds)
        incoming, schema, invalid, new_cols = versioning.apply_mapping(parsed.df, raw_body, target_schema, body.mapping)
        old_df = versioning.read_snapshot(_version(db, ds).storage_path)
        pk = body.primary_key if body.primary_key is not None else (ds.primary_key or [])
    missing_pk = [k for k in pk if k not in [c["name"] for c in schema]]
    if missing_pk:
        raise HTTPException(400, f"Primary key column(s) not in dataset: {', '.join(missing_pk)}")
    if body.mode == "merge" and not pk:
        raise HTTPException(400, "Merge needs a primary key to match records. Choose a key column or use append/replace.")

    mode = "create" if body.mode == "create" else body.mode
    try:
        snapshot, summary = versioning.compute_new_snapshot(mode, old_df, incoming, schema, pk)
    except ValueError as exc:
        raise HTTPException(400, str(exc))

    file_quality = ingest.quality_report(incoming, invalid, pk)
    snap_quality = ingest.quality_report(snapshot, {}, pk)
    summary["validation_failures"] = file_quality["invalid_cells"]
    summary["validation_issues"] = file_quality["issues"][:20]
    summary["new_columns"] = new_cols
    summary["previous_version"] = ds.current_version or None
    new_version = (ds.current_version or 0) + 1
    summary["current_version"] = new_version

    path = versioning.write_snapshot(snapshot, user.org_id, ds.id, new_version)
    raw_copy = versioning.dataset_dir(user.org_id, ds.id) / f"v{new_version:05d}_source{Path(up.file_path).suffix}"
    shutil.copyfile(up.file_path, raw_copy)
    dv = DatasetVersion(org_id=user.org_id, dataset_id=ds.id, version=new_version, storage_path=path, raw_file_path=str(raw_copy),
                        source_filename=up.filename, sheet_name=parsed.name, mode=body.mode, row_count=int(len(snapshot)),
                        change_summary=summary, schema=schema, created_by=user.id)
    db.add(dv)
    db.flush()
    db.add(DataQualityResult(org_id=user.org_id, dataset_version_id=dv.id, score=snap_quality["score"],
                             missing_cells=snap_quality["missing_cells"], duplicate_rows=snap_quality["duplicate_rows"],
                             invalid_cells=file_quality["invalid_cells"], details={"file": file_quality, "snapshot": snap_quality}))
    now = datetime.now(timezone.utc)
    ds.primary_key = pk
    ds.current_version = new_version
    ds.row_count = int(len(snapshot))
    ds.column_count = len(schema)
    ds.quality_score = snap_quality["score"]
    ds.last_synced_at = now
    _sync_columns(db, ds, snapshot, schema)
    if ds.data_source_id:
        src = db.get(DataSource, ds.data_source_id)
        if src:
            src.last_sync_at = now
    db.add(DataRefreshJob(org_id=user.org_id, dataset_id=ds.id, data_source_id=ds.data_source_id, trigger="upload", status="succeeded",
                          attempts=1, started_at=started, finished_at=now, dataset_version_id=dv.id,
                          log=[{"at": now.isoformat(), "message": f"{body.mode} from {up.filename}: +{summary['added']} new, "
                                f"{summary['updated']} updated, {summary['duplicates_in_file'] + summary['duplicates_skipped']} duplicates"}]))
    up.status = "committed"
    audit(db, user, f"dataset.{body.mode}", "dataset", ds.id, {"version": new_version, "file": up.filename,
          "added": summary["added"], "updated": summary["updated"], "removed": summary["removed"]}, request)
    db.commit()
    db.refresh(ds)
    return {"dataset": dataset_out(ds), "version": version_out(dv, user.email), "quality": snap_quality, "file_quality": file_quality}


@router.delete("/uploads/{upload_id}", status_code=204)
def discard_upload(upload_id: str, user: User = Depends(require("datasets.upload")), db: Session = Depends(get_db)):
    up = db.get(Upload, upload_id)
    if not up or up.org_id != user.org_id:
        raise HTTPException(404, "Upload not found")
    if up.status == "staged":
        Path(up.file_path).unlink(missing_ok=True)
        up.status = "discarded"
        db.commit()


# --------------------------------------------------------------------------- datasets
@router.get("/datasets")
def list_datasets(user: User = Depends(require("datasets.view")), db: Session = Depends(get_db)):
    rows = db.scalars(select(Dataset).where(Dataset.org_id == user.org_id).order_by(Dataset.updated_at.desc())).all()
    return [dataset_out(d) for d in rows]


@router.get("/datasets/{dataset_id}")
def get_dataset(dataset_id: str, user: User = Depends(require("datasets.view")), db: Session = Depends(get_db)):
    ds = _dataset(db, user, dataset_id)
    out = dataset_out(ds, detail=True)
    dv = _version(db, ds) if ds.current_version else None
    if dv:
        dq = db.scalar(select(DataQualityResult).where(DataQualityResult.dataset_version_id == dv.id))
        out["quality"] = dq.details.get("snapshot") if dq else None
        out["latest_change"] = dv.change_summary
    out["calculated_fields"] = [
        {"id": c.id, "name": c.name, "expression": c.expression, "kind": c.kind}
        for c in db.scalars(select(CalculatedField).where(CalculatedField.dataset_id == ds.id)).all()
    ]
    return out


class DatasetPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    primary_key: list[str] | None = None
    column_types: dict[str, str] | None = None  # column -> semantic_type


SEMANTIC = {"date", "currency", "numeric", "categorical", "text", "boolean", "identifier"}


@router.patch("/datasets/{dataset_id}")
def patch_dataset(dataset_id: str, body: DatasetPatch, request: Request, user: User = Depends(require("datasets.upload")), db: Session = Depends(get_db)):
    ds = _dataset(db, user, dataset_id)
    if body.name and body.name != ds.name:
        if db.scalar(select(Dataset.id).where(Dataset.org_id == user.org_id, Dataset.name == body.name)):
            raise HTTPException(409, "Name already in use")
        ds.name = body.name
    if body.description is not None:
        ds.description = body.description
    names = {c.name: c for c in ds.columns}
    if body.primary_key is not None:
        bad = [k for k in body.primary_key if k not in names]
        if bad:
            raise HTTPException(400, f"Unknown column(s): {', '.join(bad)}")
        ds.primary_key = body.primary_key
        for c in ds.columns:
            c.is_primary_key = c.name in body.primary_key
    for col, sem in (body.column_types or {}).items():
        if col not in names or sem not in SEMANTIC:
            raise HTTPException(400, f"Invalid column type change: {col} -> {sem}")
        names[col].semantic_type = sem
    audit(db, user, "dataset.updated", "dataset", ds.id, body.model_dump(exclude_unset=True), request)
    db.commit()
    db.refresh(ds)
    return dataset_out(ds, detail=True)


@router.delete("/datasets/{dataset_id}", status_code=204)
def delete_dataset(dataset_id: str, request: Request, user: User = Depends(require("datasets.delete")), db: Session = Depends(get_db)):
    ds = _dataset(db, user, dataset_id)
    audit(db, user, "dataset.deleted", "dataset", ds.id, {"name": ds.name, "versions": ds.current_version}, request)
    db.delete(ds)
    db.commit()
    shutil.rmtree(versioning.dataset_dir(user.org_id, dataset_id), ignore_errors=True)


@router.get("/datasets/{dataset_id}/versions")
def list_versions(dataset_id: str, user: User = Depends(require("datasets.view")), db: Session = Depends(get_db)):
    ds = _dataset(db, user, dataset_id)
    rows = db.execute(
        select(DatasetVersion, User.email, DataQualityResult.score)
        .outerjoin(User, User.id == DatasetVersion.created_by)
        .outerjoin(DataQualityResult, DataQualityResult.dataset_version_id == DatasetVersion.id)
        .where(DatasetVersion.dataset_id == ds.id).order_by(DatasetVersion.version.desc())
    ).all()
    return [{**version_out(v, e), "quality_score": s} for v, e, s in rows]


@router.get("/datasets/{dataset_id}/rows")
def dataset_rows(dataset_id: str, version: int | None = None, offset: int = 0, limit: int = Query(100, le=1000),
                 user: User = Depends(require("datasets.view")), db: Session = Depends(get_db)):
    ds = _dataset(db, user, dataset_id)
    dv = _version(db, ds, version)
    try:
        res = qe.execute(qe.QuerySpec(limit=limit, offset=offset), dv.storage_path, dv.schema, _fy(db, user))
    except qe.QueryError as exc:
        raise HTTPException(400, str(exc))
    res["dataset_version"] = dv.version
    return res


@router.post("/datasets/{dataset_id}/versions/{version}/restore")
def restore_version(dataset_id: str, version: int, request: Request, user: User = Depends(require("datasets.upload")), db: Session = Depends(get_db)):
    """Restore = create a NEW version with the content of an old one (history is preserved)."""
    ds = _dataset(db, user, dataset_id)
    old_v = _version(db, ds, version)
    cur_v = _version(db, ds)
    if old_v.version == cur_v.version:
        raise HTTPException(400, "That version is already current")
    restored = versioning.read_snapshot(old_v.storage_path)
    current = versioning.read_snapshot(cur_v.storage_path)
    schema = old_v.schema
    pk = [k for k in (ds.primary_key or []) if k in [c["name"] for c in schema]]
    snapshot, summary = versioning.compute_new_snapshot("replace", current, restored, schema, pk)
    new_version = ds.current_version + 1
    summary.update(previous_version=ds.current_version, current_version=new_version, restored_from=old_v.version, new_columns=[], validation_failures=0)
    path = versioning.write_snapshot(snapshot, user.org_id, ds.id, new_version)
    dv = DatasetVersion(org_id=user.org_id, dataset_id=ds.id, version=new_version, storage_path=path, source_filename=old_v.source_filename,
                        sheet_name=old_v.sheet_name, mode="restore", row_count=int(len(snapshot)), change_summary=summary, schema=schema, created_by=user.id)
    db.add(dv)
    db.flush()
    q = ingest.quality_report(snapshot, {}, pk)
    db.add(DataQualityResult(org_id=user.org_id, dataset_version_id=dv.id, score=q["score"], missing_cells=q["missing_cells"],
                             duplicate_rows=q["duplicate_rows"], details={"snapshot": q}))
    ds.current_version, ds.row_count, ds.column_count, ds.quality_score = new_version, int(len(snapshot)), len(schema), q["score"]
    ds.last_synced_at = datetime.now(timezone.utc)
    _sync_columns(db, ds, snapshot, schema)
    audit(db, user, "dataset.restored", "dataset", ds.id, {"from_version": old_v.version, "new_version": new_version}, request)
    db.commit()
    return version_out(dv, user.email)


@router.get("/datasets/{dataset_id}/compare")
def compare_versions(dataset_id: str, base: int, target: int, user: User = Depends(require("datasets.view")), db: Session = Depends(get_db)):
    """Historical snapshot comparison between any two versions."""
    ds = _dataset(db, user, dataset_id)
    b, t = _version(db, ds, base), _version(db, ds, target)
    schema = list(t.schema)
    names = {c["name"] for c in schema}
    schema += [c for c in b.schema if c["name"] not in names]
    pk = [k for k in (ds.primary_key or []) if k in names]
    _, summary = versioning.compute_new_snapshot("replace", versioning.read_snapshot(b.storage_path), versioning.read_snapshot(t.storage_path), schema, pk)
    summary.update(base_version=base, target_version=target, matched_by=pk or "full row")
    summary["columns_added"] = sorted(names - {c["name"] for c in b.schema})
    summary["columns_removed"] = sorted({c["name"] for c in b.schema} - names)
    return summary


@router.get("/datasets/{dataset_id}/export")
def export_dataset(dataset_id: str, format: str = Query("csv", pattern="^(csv|xlsx)$"), version: int | None = None,
                   request: Request = None, user: User = Depends(require("exports.run")), db: Session = Depends(get_db)):
    ds = _dataset(db, user, dataset_id)
    dv = _version(db, ds, version)
    df = versioning.read_snapshot(dv.storage_path)
    buf = io.BytesIO()
    fname = f"{ds.name}_v{dv.version}".replace(" ", "_")
    if format == "csv":
        buf.write(df.to_csv(index=False).encode("utf-8-sig"))
        media = "text/csv"
    else:
        with pd.ExcelWriter(buf, engine="openpyxl") as xw:
            df.to_excel(xw, index=False, sheet_name=ds.name[:31] or "Data")
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    buf.seek(0)
    audit(db, user, "dataset.exported", "dataset", ds.id, {"format": format, "version": dv.version}, request)
    db.commit()
    return StreamingResponse(buf, media_type=media, headers={"Content-Disposition": f'attachment; filename="{fname}.{format}"'})


def _fy(db: Session, user: User) -> int:
    return db.get(Organization, user.org_id).fiscal_year_start_month


def _calc_lookup(db: Session, ds: Dataset) -> dict[str, str]:
    return {c.name: c.expression for c in db.scalars(select(CalculatedField).where(CalculatedField.dataset_id == ds.id)).all()}


class QueryIn(qe.QuerySpec):
    version: int | None = None


@router.post("/datasets/{dataset_id}/query")
def run_query(dataset_id: str, body: QueryIn, user: User = Depends(require("datasets.view")), db: Session = Depends(get_db)):
    ds = _dataset(db, user, dataset_id)
    if not ds.current_version:
        raise HTTPException(400, "Dataset has no data yet")
    dv = _version(db, ds, body.version)
    calcs = _calc_lookup(db, ds)
    for m in body.measures:
        if m.agg == "calc":
            if m.column not in calcs:
                raise HTTPException(400, f"Unknown calculated field: {m.column}")
            m.agg, m.expression, m.alias = "expr", calcs[m.column], m.alias or m.column
    try:
        res = qe.execute(body, dv.storage_path, dv.schema, _fy(db, user))
    except qe.QueryError as exc:
        raise HTTPException(400, str(exc))
    res["dataset_version"] = dv.version
    res["last_synced_at"] = ds.last_synced_at
    return res


@router.get("/datasets/{dataset_id}/columns/{column}/values")
def column_values(dataset_id: str, column: str, search: str | None = None, user: User = Depends(require("datasets.view")), db: Session = Depends(get_db)):
    ds = _dataset(db, user, dataset_id)
    dv = _version(db, ds)
    try:
        return qe.distinct_values(dv.storage_path, column, dv.schema, search=search)
    except qe.QueryError as exc:
        raise HTTPException(400, str(exc))


class CalcIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    expression: str = Field(min_length=1, max_length=2000)


@router.post("/datasets/{dataset_id}/calculated-fields", status_code=201)
def add_calc(dataset_id: str, body: CalcIn, request: Request, user: User = Depends(require("dashboards.edit")), db: Session = Depends(get_db)):
    ds = _dataset(db, user, dataset_id)
    dv = _version(db, ds)
    try:
        qe.execute(qe.QuerySpec(measures=[qe.Measure(agg="expr", expression=body.expression, alias=body.name)]), dv.storage_path, dv.schema)
    except qe.QueryError as exc:
        raise HTTPException(400, f"Invalid formula: {exc}")
    if db.scalar(select(CalculatedField.id).where(CalculatedField.dataset_id == ds.id, CalculatedField.name == body.name)):
        raise HTTPException(409, "A calculated field with this name already exists")
    cf = CalculatedField(org_id=user.org_id, dataset_id=ds.id, name=body.name, expression=body.expression, kind="measure")
    db.add(cf)
    audit(db, user, "calculated_field.created", "dataset", ds.id, {"name": body.name, "expression": body.expression}, request)
    db.commit()
    return {"id": cf.id, "name": cf.name, "expression": cf.expression, "kind": cf.kind}


@router.delete("/datasets/{dataset_id}/calculated-fields/{field_id}", status_code=204)
def delete_calc(dataset_id: str, field_id: str, user: User = Depends(require("dashboards.edit")), db: Session = Depends(get_db)):
    ds = _dataset(db, user, dataset_id)
    cf = db.get(CalculatedField, field_id)
    if not cf or cf.dataset_id != ds.id:
        raise HTTPException(404, "Calculated field not found")
    db.delete(cf)
    db.commit()
