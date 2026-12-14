from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core import jobs
from ..core.audit import audit
from ..core.context import Context, get_context
from ..core.db import get_db
from ..core.models import AuditLog, Dataset, Job, Output, Sheet, Template
from ..core.storage import storage

router = APIRouter(prefix="/api", tags=["operations"])


def job_out(j: Job, full: bool = False) -> dict:
    o = {"id": j.id, "kind": j.kind, "status": j.status, "progress": j.progress, "message": j.message, "attempts": j.attempts,
         "error": j.error, "template_id": j.template_id, "name": (j.params or {}).get("name") or (j.params or {}).get("dataset_id"),
         "created_at": j.created_at.isoformat(), "started_at": j.started_at.isoformat() if j.started_at else None,
         "finished_at": j.finished_at.isoformat() if j.finished_at else None,
         "checkpoint_stages": [k for k in (j.checkpoint or {}) if k in ("master_committed", "outputs")]}
    if full:
        o.update(result=j.result, logs=j.logs, params=j.params)
    return o


@router.get("/jobs")
def list_jobs(kind: str | None = None, limit: int = 200, db: Session = Depends(get_db), ctx: Context = Depends(get_context)):
    q = select(Job).where(Job.tenant_id == ctx.tenant_id)
    if kind:
        q = q.where(Job.kind == kind)
    return [job_out(j) for j in db.scalars(q.order_by(Job.created_at.desc()).limit(limit))]


@router.get("/jobs/{job_id}")
def get_job(job_id: str, db: Session = Depends(get_db), ctx: Context = Depends(get_context)):
    return job_out(_job(db, ctx, job_id), full=True)


@router.post("/jobs/{job_id}/retry")
def retry_job(job_id: str, db: Session = Depends(get_db), ctx: Context = Depends(get_context)):
    j = _job(db, ctx, job_id)
    if j.status not in ("failed", "cancelled"):
        raise HTTPException(409, f"Job is {j.status}; only failed or cancelled jobs can be retried")
    jobs.retry(db, j)
    audit(db, ctx.tenant_id, "job.retried", "job", j.id, user_id=ctx.user_id)
    db.commit()
    return job_out(j)


@router.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: str, db: Session = Depends(get_db), ctx: Context = Depends(get_context)):
    j = _job(db, ctx, job_id)
    if j.status not in ("queued", "running"):
        raise HTTPException(409, f"Job is {j.status}")
    jobs.cancel(db, j)
    return job_out(j)


def _job(db, ctx, job_id) -> Job:
    j = db.get(Job, job_id)
    if j is None or j.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Job not found")
    return j


def out_out(o: Output) -> dict:
    return {"id": o.id, "job_id": o.job_id, "kind": o.kind, "file_name": o.file_name, "format": o.format, "size_bytes": o.size_bytes,
            "row_count": o.row_count, "meta": o.meta, "created_at": o.created_at.isoformat()}


@router.get("/outputs")
def list_outputs(job_id: str | None = None, db: Session = Depends(get_db), ctx: Context = Depends(get_context)):
    q = select(Output).where(Output.tenant_id == ctx.tenant_id)
    if job_id:
        q = q.where(Output.job_id == job_id)
    return [out_out(o) for o in db.scalars(q.order_by(Output.created_at.desc()))]


@router.get("/outputs/{oid}/download")
def download(oid: str, db: Session = Depends(get_db), ctx: Context = Depends(get_context)):
    o = db.get(Output, oid)
    if o is None or o.tenant_id != ctx.tenant_id:
        raise HTTPException(404)
    audit(db, ctx.tenant_id, "output.downloaded", "output", oid, user_id=ctx.user_id, file=o.file_name)
    db.commit()
    media = {"xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "csv": "text/csv"}.get(o.format, "application/octet-stream")
    return FileResponse(storage.path(o.storage_path), media_type=media, filename=o.file_name)


@router.delete("/outputs/{oid}")
def delete_output(oid: str, db: Session = Depends(get_db), ctx: Context = Depends(get_context)):
    o = db.get(Output, oid)
    if o is None or o.tenant_id != ctx.tenant_id:
        raise HTTPException(404)
    storage.delete_prefix(o.storage_path)
    db.delete(o)
    audit(db, ctx.tenant_id, "output.deleted", "output", oid, user_id=ctx.user_id, file=o.file_name)
    db.commit()
    return {"deleted": oid}


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), ctx: Context = Depends(get_context)):
    t = ctx.tenant_id
    files = db.scalar(select(func.count()).select_from(Dataset).where(Dataset.tenant_id == t, Dataset.file_type != "zip")) or 0
    records = db.scalar(select(func.coalesce(func.sum(Sheet.row_count), 0)).join(Dataset).where(Dataset.tenant_id == t)) or 0
    done = db.scalars(select(Job).where(Job.tenant_id == t, Job.kind == "consolidate", Job.status == "succeeded").order_by(Job.created_at)).all()
    processed = sum((j.result or {}).get("rows", 0) for j in done)
    unmatched = dup = matched = 0
    trend: dict[str, dict] = {}
    for j in done:
        st = (j.result or {}).get("stats", {})
        for s in st.get("steps", []):
            if s["type"] == "join":
                matched += s["left_matched_rows"]
                unmatched += s["left_unmatched_rows"] + s["right_unmatched_rows"]
        dup += sum(v for k, v in st.get("exception_rows", {}).items() if k.startswith(("Duplicates", "DupKeys")))
        day = j.created_at.date().isoformat()
        d = trend.setdefault(day, {"day": day, "runs": 0, "rows": 0, "seconds": 0.0})
        d["runs"] += 1; d["rows"] += (j.result or {}).get("rows", 0); d["seconds"] += st.get("elapsed_seconds", 0)
    status_counts = dict(db.execute(select(Job.status, func.count()).where(Job.tenant_id == t).group_by(Job.status)).all())
    by_source = db.execute(select(Dataset.name, func.sum(Sheet.row_count)).join(Sheet).where(Dataset.tenant_id == t)
                           .group_by(Dataset.id, Dataset.name).order_by(func.sum(Sheet.row_count).desc()).limit(10)).all()
    total_join = matched + unmatched
    return {
        "total_files": files, "total_records": int(records), "records_processed": int(processed), "consolidation_runs": len(done),
        "matched_records": matched, "unmatched_records": unmatched, "duplicate_records": dup,
        "match_rate": round(100 * matched / total_join, 2) if total_join else None,
        "templates": db.scalar(select(func.count()).select_from(Template).where(Template.tenant_id == t)) or 0,
        "avg_seconds": round(sum(d["seconds"] for d in trend.values()) / len(done), 2) if done else None,
        "job_status": status_counts, "trend": sorted(trend.values(), key=lambda d: d["day"])[-30:],
        "source_volume": [{"name": n, "rows": int(r or 0)} for n, r in by_source],
    }


@router.get("/audit")
def audit_logs(limit: int = 300, db: Session = Depends(get_db), ctx: Context = Depends(get_context)):
    rows = db.scalars(select(AuditLog).where(AuditLog.tenant_id == ctx.tenant_id).order_by(AuditLog.id.desc()).limit(limit))
    return [{"id": a.id, "action": a.action, "entity_type": a.entity_type, "entity_id": a.entity_id, "user_id": a.user_id,
             "details": a.details, "created_at": a.created_at.isoformat()} for a in rows]
