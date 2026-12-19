"""Job handlers wiring the engines to metadata + storage."""
from __future__ import annotations

import shutil
from pathlib import Path

from sqlalchemy import select

from .core import jobs
from .core.audit import audit
from .core.db import SessionLocal
from .core.models import Dataset, Output, Sheet, Template
from .core.storage import storage
from .engine import consolidate as C
from .engine.export import DATA_ROWS_PER_SHEET, render_file_name, write_csv, write_parquet, write_xlsx
from .engine.ingest import IngestError, ingest_file
from .engine.spec import ConsolidationSpec


@jobs.handler("ingest")
def ingest_job(ctx: jobs.JobContext) -> dict:
    ds_id = ctx.params["dataset_id"]
    with SessionLocal() as db:
        ds = db.get(Dataset, ds_id)
        if ds is None:
            raise IngestError("Dataset was deleted")
        ds.status = "processing"
        db.commit()
        src = storage.path(ds.storage_path)
        file_type, tenant = ds.file_type, ds.tenant_id
    ctx.progress(0.1, f"Reading {ds.name}")
    out_dir_key = f"{tenant}/datasets/{ds_id}/sheets"
    out_dir = storage.path(out_dir_key)
    if out_dir.exists():  # idempotent re-run
        shutil.rmtree(out_dir)
    try:
        results = ingest_file(src, file_type, out_dir, separator=ctx.params.get("separator"),
                              header_rows=ctx.params.get("header_rows"))
    except Exception as e:  # noqa: BLE001
        with SessionLocal() as db:
            ds = db.get(Dataset, ds_id)
            ds.status, ds.error = "failed", str(e)[:2000]
            db.commit()
        raise
    ctx.progress(0.9, f"Profiled {len(results)} sheet(s)")
    with SessionLocal() as db:
        ds = db.get(Dataset, ds_id)
        for s in list(ds.sheets):
            db.delete(s)
        db.flush()
        for r in results:
            rel = str(Path(r.parquet_path).relative_to(storage.root))
            db.add(Sheet(dataset_id=ds_id, name=r.name, position=r.position, header_row=r.header_row,
                         row_count=r.row_count, column_count=len(r.columns), parquet_path=rel, columns=r.columns))
        ds.status, ds.error = "ready", None
        audit(db, tenant, "dataset.ingested", "dataset", ds_id, sheets=len(results), rows=sum(r.row_count for r in results))
        db.commit()
    return {"dataset_id": ds_id, "sheets": [{"name": r.name, "rows": r.row_count, "columns": len(r.columns)} for r in results]}


def resolve_sheet_paths(db, tenant_id: str, spec: ConsolidationSpec) -> tuple[dict[str, str], dict[str, dict]]:
    paths, info = {}, {}
    for s in spec.sources:
        sh = db.get(Sheet, s.sheet_id)
        if sh is None or sh.dataset.tenant_id != tenant_id:
            raise C.ConsolidationError(f"Source '{s.alias}': sheet not found (was the file deleted?)")
        if sh.dataset.status != "ready":
            raise C.ConsolidationError(f"Source '{s.alias}': file '{sh.dataset.name}' is still {sh.dataset.status}")
        paths[s.alias] = str(storage.path(sh.parquet_path))
        info[s.alias] = {"file": sh.dataset.name, "sheet": sh.name, "dataset_id": sh.dataset_id}
    return paths, info


@jobs.handler("consolidate")
def consolidate_job(ctx: jobs.JobContext) -> dict:
    spec = ConsolidationSpec.model_validate(ctx.params["spec"])
    name = ctx.params.get("name") or "Consolidation"
    work_key = f"{ctx.tenant_id}/jobs/{ctx.job_id}"
    work = storage.ensure_parent(f"{work_key}/x").parent
    with SessionLocal() as db:
        paths, info = resolve_sheet_paths(db, ctx.tenant_id, spec)

    # Stage 1: consolidate (skipped on retry if already committed)
    cp = ctx.checkpoint
    if cp.get("master_committed") and Path(cp["master_path"]).exists():
        ctx.progress(0.6, "Resuming: consolidated master already committed")
        stats, exceptions, warnings, rows = cp["stats"], cp["exceptions"], cp["warnings"], cp["rows"]
        master_path = cp["master_path"]
    else:
        res = C.run(spec, paths, work, progress=ctx.progress)
        for a, i in info.items():
            if a in res.stats["sources"]:
                res.stats["sources"][a].update(i)
        stats, exceptions, warnings, rows, master_path = res.stats, res.exceptions, res.warnings, res.row_count, res.master_path
        ctx.save_checkpoint(master_committed=True, master_path=master_path, stats=stats, exceptions=exceptions,
                            warnings=warnings, rows=rows)
        if ctx.params.get("_fail_after_master"):  # test hook for recovery scenario
            ctx.params.pop("_fail_after_master")
            raise RuntimeError("Injected failure after master commit (recovery test)")

    # Stage 2: export (idempotent: outputs created once, recorded in checkpoint)
    if cp.get("outputs"):
        return {"rows": rows, "stats": stats, "warnings": warnings, "outputs": cp["outputs"]}
    ctx.progress(0.7, f"Writing {spec.output.format.upper()} output")
    fname = render_file_name(spec.output.file_name_pattern, name)
    summary = {"header": {"Run name": name, "Job": ctx.job_id, "Output": fname}, "stats": stats, "warnings": warnings}
    files = []
    fmt = spec.output.format
    # Exception sets too big for one Excel sheet are delivered as their own CSV files (never truncated).
    exc_rows = stats.get("exception_rows", {})
    big = {k: v for k, v in exceptions.items() if exc_rows.get(k, 0) > DATA_ROWS_PER_SHEET}
    small = {k: v for k, v in exceptions.items() if k not in big}
    if big:
        summary["warnings"] = [*warnings, *(f"Exception set {k} has {exc_rows[k]:,} rows; delivered as a separate CSV file instead of a sheet." for k in big)]
    if spec.output.include_exception_sheets:
        for k, v in big.items():
            t = work / f"{k}.csv.tmp"
            write_csv(t, v)
            files.append(("exception_report", f"{fname}_{k}.csv", "csv", t, exc_rows[k], {}))
    main_tmp = work / f"out.{fmt}.tmp"
    if fmt == "xlsx":
        meta = write_xlsx(main_tmp, master_path, small if spec.output.include_exception_sheets else {}, summary)
    elif fmt == "csv":
        write_csv(main_tmp, master_path); meta = {}
    else:
        write_parquet(main_tmp, master_path); meta = {}
    files.insert(0, ("master", f"{fname}.{fmt}", fmt, main_tmp, rows, meta))
    if fmt != "xlsx" and small and spec.output.include_exception_sheets:
        ctx.progress(0.85, "Writing exception workbook")
        rep_tmp = work / "report.xlsx.tmp"
        empty = work / "empty.parquet"
        import polars as pl
        pl.DataFrame({"note": ["Master written as " + fmt.upper()]}).write_parquet(empty)
        write_xlsx(rep_tmp, str(empty), small, summary)
        files.append(("exception_report", f"{fname}_Exceptions.xlsx", "xlsx", rep_tmp, sum(stats.get("exception_rows", {}).values()), {}))
    out_ids = []
    with SessionLocal() as db:
        for kind, fn, f, tmp, n, meta in files:
            key = f"{work_key}/out/{fn}"
            storage.commit(tmp, key)
            o = Output(tenant_id=ctx.tenant_id, job_id=ctx.job_id, kind=kind, file_name=fn, format=f, storage_path=key,
                       size_bytes=storage.size(key), row_count=n, meta=meta)
            db.add(o)
            db.flush()
            out_ids.append(o.id)
        audit(db, ctx.tenant_id, "consolidation.completed", "job", ctx.job_id, rows=rows, outputs=out_ids)
        db.commit()
    ctx.save_checkpoint(outputs=out_ids)
    return {"rows": rows, "stats": stats, "warnings": warnings, "outputs": out_ids}


def template_spec(db, tenant_id: str, template_id: str) -> tuple[Template, ConsolidationSpec]:
    t = db.get(Template, template_id)
    if t is None or t.tenant_id != tenant_id:
        raise C.ConsolidationError("Template not found")
    return t, ConsolidationSpec.model_validate(t.config)


__all__ = ["resolve_sheet_paths", "template_spec", "select"]
