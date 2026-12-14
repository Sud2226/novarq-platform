"""Multi-file consolidation engine (Polars lazy API).

A run takes a ConsolidationSpec and parquet paths for each source sheet and produces:
* the master dataset (Parquet, never truncated)
* exception sets: unmatched rows per join side, duplicate rows, cardinality violations
* statistics for every source and step

Nothing is materialised in memory until the final sink; joins and appends stay lazy, so Polars'
streaming engine can process inputs larger than RAM.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

import polars as pl

from .profiling import SOURCE_ROW
from .spec import ConsolidationSpec, Dedupe, RowFilter, SourceSpec, StepSpec

LINEAGE_PREFIX = "__row_"


class ConsolidationError(Exception):
    pass


@dataclass
class RunResult:
    master_path: str | None
    row_count: int
    columns: list[str]
    stats: dict
    exceptions: dict[str, str] = field(default_factory=dict)  # name -> parquet path
    warnings: list[str] = field(default_factory=list)


# ------------------------------------------------------------------ source preparation
def _filter_expr(f: RowFilter, dtype: pl.DataType) -> pl.Expr:
    col = pl.col(f.column)

    def lit(v):
        return pl.lit(v).cast(dtype, strict=False) if dtype != pl.String else pl.lit(str(v))

    match f.op:
        case "eq": return col == lit(f.value)
        case "ne": return col != lit(f.value)
        case "gt": return col > lit(f.value)
        case "gte": return col >= lit(f.value)
        case "lt": return col < lit(f.value)
        case "lte": return col <= lit(f.value)
        case "in" | "not_in":
            vals = f.value if isinstance(f.value, list) else [v.strip() for v in str(f.value).split(",")]
            e = col.is_in(pl.Series(vals).cast(dtype, strict=False).implode())
            return e if f.op == "in" else ~e
        case "contains": return col.cast(pl.String).str.contains(str(f.value), literal=True)
        case "starts_with": return col.cast(pl.String).str.starts_with(str(f.value))
        case "ends_with": return col.cast(pl.String).str.ends_with(str(f.value))
        case "is_null": return col.is_null()
        case "not_null": return col.is_not_null()
        case "between":
            lo, hi = f.value if isinstance(f.value, list) else str(f.value).split(",")
            return col.is_between(lit(lo), lit(hi))
    raise ConsolidationError(f"Unsupported filter op {f.op}")


def dedupe_frame(lf: pl.LazyFrame, d: Dedupe, label: str) -> tuple[pl.LazyFrame, pl.LazyFrame]:
    """Returns (deduplicated frame, duplicate rows frame [every row of a duplicated key])."""
    data_cols = [c for c in lf.collect_schema().names() if not c.startswith("__")]
    keys = d.keys or data_cols
    dup_mask = pl.len().over(keys) > 1
    dups = lf.filter(dup_mask).with_columns(pl.lit(label).alias("__dedupe_scope"))
    match d.action:
        case "flag":
            out = lf.with_columns(dup_mask.alias("Is_Duplicate"))
        case "keep_first":
            out = lf.unique(subset=keys, keep="first", maintain_order=True)
        case "keep_last":
            out = lf.unique(subset=keys, keep="last", maintain_order=True)
        case "drop_all":
            out = lf.filter(~dup_mask)
    return out, dups


def prepare_source(s: SourceSpec, parquet_path: str, exceptions: dict[str, pl.LazyFrame]) -> pl.LazyFrame:
    lf = pl.scan_parquet(parquet_path)
    schema = lf.collect_schema()
    missing = [c for c in (s.columns or []) + [f.column for f in s.filters] if c not in schema]
    if missing:
        raise ConsolidationError(f"Source '{s.alias}': columns not found: {', '.join(missing)}")
    if s.row_range and SOURCE_ROW in schema:
        if s.row_range.start is not None:
            lf = lf.filter(pl.col(SOURCE_ROW) >= s.row_range.start)
        if s.row_range.end is not None:
            lf = lf.filter(pl.col(SOURCE_ROW) <= s.row_range.end)
    for f in s.filters:
        lf = lf.filter(_filter_expr(f, schema[f.column]))
    keep = s.columns or [c for c in schema.names() if c != SOURCE_ROW]
    sel = [pl.col(c) for c in keep]
    if SOURCE_ROW in schema:
        sel.append(pl.col(SOURCE_ROW).alias(f"{LINEAGE_PREFIX}{s.alias}"))
    lf = lf.select(sel)
    if s.rename:
        lf = lf.rename({k: v for k, v in s.rename.items() if k in keep and v and v != k})
    if s.dedupe:
        lf, dups = dedupe_frame(lf, s.dedupe, s.alias)
        exceptions[f"Duplicates_{s.alias}"] = dups
    if s.aggregate:
        a = s.aggregate
        aggs = []
        for m in a.measures:
            name = m.alias or f"{m.fn}_{m.column}"
            c = pl.col(m.column)
            aggs.append({"sum": c.sum(), "count": c.count(), "min": c.min(), "max": c.max(), "mean": c.mean(),
                         "first": c.first(), "last": c.last(), "n_unique": c.n_unique()}[m.fn].alias(name))
        aggs.append(pl.len().alias(f"{s.alias}_record_count"))
        lf = lf.group_by(a.group_by, maintain_order=True).agg(aggs)
    return lf


# ------------------------------------------------------------------ joins
def _key_expr(col: str, dtype: pl.DataType, step: StepSpec, force_string: bool) -> pl.Expr:
    e = pl.col(col)
    if step.match_mode == "exact" and not force_string and not step.ignore_leading_zeros:
        return e
    e = e.cast(pl.String).str.strip_chars()
    if step.match_mode in ("case_insensitive", "normalized"):
        e = e.str.to_uppercase()
    if step.match_mode == "normalized":
        e = e.str.replace_all(r"[^0-9A-Z]", "")
    if step.ignore_leading_zeros:
        e = e.str.strip_chars_start("0")
    return e


def join_step(left: pl.LazyFrame, right: pl.LazyFrame, step: StepSpec, left_label: str, stats: dict,
              exceptions: dict[str, pl.LazyFrame], warnings: list[str]) -> pl.LazyFrame:
    if not step.left_on or len(step.left_on) != len(step.right_on):
        raise ConsolidationError(f"Join with '{step.source}': left_on and right_on must be non-empty and the same length")
    ls, rs = left.collect_schema(), right.collect_schema()
    for c in step.left_on:
        if c not in ls:
            raise ConsolidationError(f"Join with '{step.source}': left key '{c}' not in current master. Available: {', '.join(n for n in ls.names() if not n.startswith('__'))}")
    for c in step.right_on:
        if c not in rs:
            raise ConsolidationError(f"Join with '{step.source}': right key '{c}' not in source. Available: {', '.join(n for n in rs.names() if not n.startswith('__'))}")
    lk = [f"__lk{i}" for i in range(len(step.left_on))]
    rk = [f"__rk{i}" for i in range(len(step.right_on))]
    L = left.with_columns([_key_expr(c, ls[c], step, ls[c] != rs[r]).alias(k) for c, r, k in zip(step.left_on, step.right_on, lk)])
    R = right.with_columns([_key_expr(r, rs[r], step, ls[c] != rs[r]).alias(k) for c, r, k in zip(step.left_on, step.right_on, rk)])

    # --- statistics & cardinality (computed with cheap aggregations, not the join itself)
    Lk, Rk = L.select(lk).rename(dict(zip(lk, rk))), R.select(rk)
    q = pl.collect_all([
        L.select(pl.len()),
        R.select(pl.len()),
        Lk.join(Rk.unique(), on=rk, how="semi").select(pl.len()),
        Rk.join(Lk.unique(), on=rk, how="semi").select(pl.len()),
        Lk.group_by(rk).len().filter(pl.col("len") > 1).select(pl.len(), pl.col("len").sum().alias("rows")),
        Rk.group_by(rk).len().filter(pl.col("len") > 1).select(pl.len(), pl.col("len").sum().alias("rows")),
        L.select(pl.any_horizontal([pl.col(k).is_null() for k in lk]).sum()),
        R.select(pl.any_horizontal([pl.col(k).is_null() for k in rk]).sum()),
    ])
    left_rows, right_rows = q[0].item(), q[1].item()
    left_matched, right_matched = q[2].item(), q[3].item()
    ldup_keys, ldup_rows = q[4].row(0)
    rdup_keys, rdup_rows = q[5].row(0)
    s = {
        "type": "join", "source": step.source, "left": left_label, "how": step.how, "match_mode": step.match_mode,
        "keys": [f"{a} = {step.source}.{b}" for a, b in zip(step.left_on, step.right_on)],
        "left_rows": left_rows, "right_rows": right_rows,
        "left_matched_rows": left_matched, "left_unmatched_rows": left_rows - left_matched,
        "right_matched_rows": right_matched, "right_unmatched_rows": right_rows - right_matched,
        "left_duplicate_keys": ldup_keys, "left_duplicate_key_rows": ldup_rows or 0,
        "right_duplicate_keys": rdup_keys, "right_duplicate_key_rows": rdup_rows or 0,
        "left_null_keys": q[6].item(), "right_null_keys": q[7].item(),
    }
    violations = []
    if step.cardinality in ("1:1", "1:m") and ldup_keys:
        violations.append(f"left side has {ldup_keys} duplicated key(s)")
    if step.cardinality in ("1:1", "m:1") and rdup_keys:
        violations.append(f"'{step.source}' has {rdup_keys} duplicated key(s)")
    if violations:
        msg = f"Join with '{step.source}' declared {step.cardinality} but " + " and ".join(violations)
        if step.on_violation == "error":
            raise ConsolidationError(msg + ". Fix the data, dedupe the source, or relax the cardinality.")
        warnings.append(msg + ". Rows were multiplied accordingly (see duplicate sheets).")
        if ldup_keys:
            exceptions[f"DupKeys_{left_label}"] = L.filter(pl.len().over(lk) > 1).drop(lk)
        if rdup_keys:
            exceptions[f"DupKeys_{step.source}"] = R.filter(pl.len().over(rk) > 1).drop(rk)
    s["cardinality"] = step.cardinality
    s["cardinality_ok"] = not violations
    stats.setdefault("steps", []).append(s)

    # --- unmatched sets (exception sheets)
    if s["left_unmatched_rows"]:
        exceptions[f"Unmatched_{left_label}_vs_{step.source}"[:60]] = L.join(R.select(rk).unique(), left_on=lk, right_on=rk, how="anti").drop(lk)
    if s["right_unmatched_rows"]:
        exceptions[f"Unmatched_{step.source}"[:60]] = R.join(L.select(lk).unique(), left_on=rk, right_on=lk, how="anti").drop(rk)

    # --- the join itself; avoid name clashes by suffixing the right side with its alias
    if step.how in ("anti", "semi"):
        return L.join(R, left_on=lk, right_on=rk, how=step.how).drop(lk)
    joined = L.join(R, left_on=lk, right_on=rk, how=step.how, suffix=f"_{step.source}", coalesce=False, maintain_order="left_right")
    js = joined.collect_schema()
    # Same-named key columns: keep one, filled from whichever side has it (matters for full/right joins)
    fixes, drops = [], [*lk, *rk]
    for a, b in zip(step.left_on, step.right_on):
        dup = f"{b}_{step.source}" if b == a else None
        if dup and dup in js:
            fixes.append(pl.coalesce(pl.col(a), pl.col(dup)).alias(a))
            drops.append(dup)
    if fixes:
        joined = joined.with_columns(fixes)
    return joined.drop([d for d in drops if d in js])


def append_step(left: pl.LazyFrame, right: pl.LazyFrame, step: StepSpec, left_label: str, stats: dict) -> pl.LazyFrame:
    parts = [left, right]
    if step.add_source_column:
        ls = left.collect_schema()
        parts = [left if "Source_Name" in ls else left.with_columns(pl.lit(left_label).alias("Source_Name")),
                 right.with_columns(pl.lit(step.source).alias("Source_Name"))]
    lr, rr = pl.collect_all([left.select(pl.len()), right.select(pl.len())])
    ln, rn = set(left.collect_schema().names()), set(right.collect_schema().names())
    stats.setdefault("steps", []).append({
        "type": "append", "source": step.source, "left_rows": lr.item(), "right_rows": rr.item(),
        "columns_only_in_master": sorted(c for c in ln - rn if not c.startswith("__")),
        "columns_only_in_source": sorted(c for c in rn - ln if not c.startswith("__")),
    })
    return pl.concat(parts, how="diagonal_relaxed")


# ------------------------------------------------------------------ plan / run
def build_plan(spec: ConsolidationSpec, sheet_paths: dict[str, str], preview_rows: int | None = None,
               with_stats: bool = True) -> tuple[pl.LazyFrame, dict, dict[str, pl.LazyFrame], list[str]]:
    aliases = [s.alias for s in spec.sources]
    if len(set(aliases)) != len(aliases):
        raise ConsolidationError("Source aliases must be unique")
    stats: dict = {"sources": {}}
    exceptions: dict[str, pl.LazyFrame] = {}
    warnings: list[str] = []
    frames: dict[str, pl.LazyFrame] = {}
    for s in spec.sources:
        if s.alias not in sheet_paths:
            raise ConsolidationError(f"Sheet for source '{s.alias}' not found")
        frames[s.alias] = prepare_source(s, sheet_paths[s.alias], exceptions)
    used = {spec.base} | {st.source for st in spec.steps}
    unused = [a for a in aliases if a not in used]
    if unused:
        warnings.append(f"Sources not used by any step: {', '.join(unused)}")

    if with_stats:
        counts = pl.collect_all([frames[a].select(pl.len()) for a in aliases])
        for a, c in zip(aliases, counts):
            stats["sources"][a] = {"rows": c.item(), "columns": len([n for n in frames[a].collect_schema().names() if not n.startswith("__")])}

    cur = frames[spec.base]
    if preview_rows:
        cur = cur.head(preview_rows)
    label = spec.base
    for step in spec.steps:
        if step.source not in frames:
            raise ConsolidationError(f"Step references unknown source '{step.source}'")
        if step.source == spec.base:
            raise ConsolidationError("A step cannot reference the base source")
        right = frames[step.source]
        if step.type == "join":
            if with_stats:
                cur = join_step(cur, right, step, label, stats, exceptions, warnings)
            else:
                cur = join_step(cur, right, step, label, {}, {}, [])
        else:
            cur = append_step(cur, right, step, label, stats if with_stats else {})
        label = "master"

    if spec.dedupe:
        cur, dups = dedupe_frame(cur, spec.dedupe, "master")
        exceptions["Duplicates_master"] = dups

    cur = apply_output_columns(cur, spec)
    return cur, stats, exceptions, warnings


def apply_output_columns(lf: pl.LazyFrame, spec: ConsolidationSpec) -> pl.LazyFrame:
    o = spec.output
    names = lf.collect_schema().names()
    if o.sort:
        bad = [c for c in o.sort if c not in names]
        if bad:
            raise ConsolidationError(f"Sort columns not found: {', '.join(bad)}")
        lf = lf.sort(o.sort, descending=o.sort_descending, nulls_last=True, maintain_order=True)
    lineage = [c for c in names if c.startswith(LINEAGE_PREFIX)] if o.include_lineage else []
    if o.columns:
        missing = [c.source for c in o.columns if c.source not in names]
        if missing:
            raise ConsolidationError(f"Output columns not found in consolidated data: {', '.join(missing)}")
        exprs = [pl.col(c.source).alias(c.name or c.source) for c in o.columns]
        outn = [c.name or c.source for c in o.columns]
        if len(set(outn)) != len(outn):
            raise ConsolidationError("Output column names must be unique")
    else:
        exprs = [pl.col(c) for c in names if not c.startswith("__")]
    return lf.select(exprs + [pl.col(c) for c in lineage])


def available_columns(spec: ConsolidationSpec, sheet_paths: dict[str, str]) -> list[dict]:
    """Columns of the consolidated result before output selection (for the column picker)."""
    s2 = spec.model_copy(deep=True)
    s2.output.columns = None
    s2.output.sort = []
    lf, _, _, _ = build_plan(s2, sheet_paths, with_stats=False)
    return [{"name": n, "dtype": str(t)} for n, t in lf.collect_schema().items() if not n.startswith("__")]


def preview(spec: ConsolidationSpec, sheet_paths: dict[str, str], rows: int = 100) -> dict:
    t = time.perf_counter()
    lf, _, _, warnings = build_plan(spec, sheet_paths, preview_rows=rows, with_stats=False)
    df = lf.head(rows).collect()
    return {"columns": [{"name": n, "dtype": str(t)} for n, t in df.schema.items()], "rows": _jsonable(df),
            "warnings": warnings, "elapsed_ms": round((time.perf_counter() - t) * 1000)}


def run(spec: ConsolidationSpec, sheet_paths: dict[str, str], work_dir: Path, progress=lambda p, m: None) -> RunResult:
    work_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    progress(0.05, "Planning and profiling sources")
    lf, stats, exc, warnings = build_plan(spec, sheet_paths)
    progress(0.35, "Writing consolidated master")
    master = work_dir / "master.parquet"
    tmp = work_dir / "master.parquet.tmp"
    lf.sink_parquet(tmp, row_group_size=256_000)
    tmp.replace(master)
    out_lf = pl.scan_parquet(master)
    rows = out_lf.select(pl.len()).collect().item()
    progress(0.6, "Writing exception sets")
    exc_paths = {}
    for i, (name, elf) in enumerate(exc.items()):
        p = work_dir / f"exc_{i}.parquet"
        elf.sink_parquet(p)
        n = pl.scan_parquet(p).select(pl.len()).collect().item()
        if n:
            exc_paths[name] = str(p)
        else:
            p.unlink(missing_ok=True)
    stats["master_rows"] = rows
    stats["master_columns"] = len(out_lf.collect_schema())
    stats["exception_rows"] = {k: pl.scan_parquet(v).select(pl.len()).collect().item() for k, v in exc_paths.items()}
    stats["elapsed_seconds"] = round(time.perf_counter() - t0, 3)
    return RunResult(str(master), rows, out_lf.collect_schema().names(), stats, exc_paths, warnings)


def _jsonable(df: pl.DataFrame) -> list[dict]:
    conv = df.with_columns([pl.col(c).cast(pl.String) for c, t in df.schema.items() if t.is_temporal() or isinstance(t, (pl.Decimal, pl.List, pl.Struct))])
    return conv.to_dicts()
