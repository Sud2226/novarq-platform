"""Dataset versioning and incremental updates (append / merge / replace).

Every commit writes a NEW immutable Parquet snapshot; earlier versions are never
modified or deleted, so history can always be inspected, compared or restored.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from ..config import get_settings
from . import ingest

MODES = ("create", "append", "merge", "replace")
SAMPLE = 10


def dataset_dir(org_id: str, dataset_id: str) -> Path:
    d = get_settings().storage_dir / org_id / "datasets" / dataset_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def upload_dir(org_id: str) -> Path:
    d = get_settings().storage_dir / org_id / "uploads"
    d.mkdir(parents=True, exist_ok=True)
    return d


def write_snapshot(df: pd.DataFrame, org_id: str, dataset_id: str, version: int) -> str:
    path = dataset_dir(org_id, dataset_id) / f"v{version:05d}.parquet"
    if path.exists():
        raise RuntimeError("Refusing to overwrite an existing dataset version")
    to_store = df.copy()
    for c in to_store.columns:
        if str(to_store[c].dtype) == "string":
            to_store[c] = to_store[c].astype(object)
        if str(to_store[c].dtype) == "boolean":
            to_store[c] = to_store[c].astype(object)
    to_store.to_parquet(path, index=False)
    return str(path)


def read_snapshot(path: str) -> pd.DataFrame:
    return pd.read_parquet(path)


# --------------------------------------------------------------------------- shaping incoming data
def apply_mapping(
    incoming: pd.DataFrame,
    raw_incoming: pd.DataFrame | None,
    target_schema: list[dict],
    mapping: dict[str, str | None] | None,
) -> tuple[pd.DataFrame, list[dict], dict[str, int], list[str]]:
    """Rename/coerce incoming columns onto the target schema.

    Returns (frame aligned to the target schema + any new columns, new schema,
    invalid counts per column, list of newly added columns).
    """
    target_types = {c["name"]: c for c in target_schema}
    lower_lookup = {c["name"].lower(): c["name"] for c in target_schema}
    if mapping is None:
        mapping = {src: lower_lookup.get(src.lower(), src) for src in incoming.columns}
    out: dict[str, pd.Series] = {}
    invalid: dict[str, int] = {}
    new_cols: list[str] = []
    schema = [dict(c) for c in target_schema]
    for src, dst in mapping.items():
        if not dst or src not in incoming.columns:
            continue  # explicitly ignored column
        if dst in target_types:
            dtype = target_types[dst]["data_type"]
            source = raw_incoming[src] if raw_incoming is not None and src in raw_incoming.columns else incoming[src]
            if str(incoming[src].dtype).startswith("datetime") and dtype == "date":
                coerced = incoming[src]
            else:
                coerced = ingest.coerce_to(source.astype(object), dtype)
            was_blank = source.map(ingest._is_blank) if source.dtype == object else source.isna()
            invalid[dst] = int((coerced.isna() & ~was_blank.astype(bool)).sum())
            out[dst] = coerced
        else:
            out[dst] = incoming[src]
            new_cols.append(dst)
            invalid[dst] = 0
    for c in target_schema:  # columns missing from the new file become empty
        if c["name"] not in out:
            out[c["name"]] = pd.Series([None] * len(incoming), dtype=_empty_dtype(c["data_type"]))
    frame = pd.DataFrame(out, index=incoming.index)
    for name in new_cols:
        dt, sem = _infer_dtype(frame[name])
        schema.append({"name": name, "data_type": dt, "semantic_type": sem})
    order = [c["name"] for c in schema]
    return frame[order].reset_index(drop=True), schema, invalid, new_cols


def _empty_dtype(dt: str):
    return {"date": "datetime64[ns]", "number": "float64", "integer": "float64", "boolean": "boolean"}.get(dt, "string")


def _infer_dtype(s: pd.Series) -> tuple[str, str]:
    k = str(s.dtype)
    if k.startswith("datetime"):
        return "date", "date"
    if k == "boolean":
        return "boolean", "boolean"
    if k.startswith("float") or k.startswith("int"):
        return "number", "numeric"
    return "string", "categorical"


def align(old: pd.DataFrame, new: pd.DataFrame, schema: list[dict]) -> tuple[pd.DataFrame, pd.DataFrame]:
    cols = [c["name"] for c in schema]
    for c in schema:
        for df in (old, new):
            if c["name"] not in df.columns:
                df[c["name"]] = pd.Series([None] * len(df), dtype=_empty_dtype(c["data_type"]))
    old = old[cols].copy()
    new = new[cols].copy()
    for c in schema:
        n = c["name"]
        if c["data_type"] == "date":
            old[n] = pd.to_datetime(old[n], errors="coerce")
            new[n] = pd.to_datetime(new[n], errors="coerce")
        elif c["data_type"] in ("number", "integer"):
            old[n] = pd.to_numeric(old[n], errors="coerce").astype("float64")
            new[n] = pd.to_numeric(new[n], errors="coerce").astype("float64")
        elif c["data_type"] == "boolean":
            old[n] = old[n].astype("boolean")
            new[n] = new[n].astype("boolean")
        else:
            old[n] = old[n].astype("string")
            new[n] = new[n].astype("string")
    return old, new


def _row_hash(df: pd.DataFrame) -> pd.Series:
    if df.empty:
        return pd.Series([], dtype="uint64")
    return pd.util.hash_pandas_object(df.astype(str), index=False)


def _key_tuple(df: pd.DataFrame, key: list[str]) -> pd.Series:
    return df[key].astype(str).agg("␟".join, axis=1)


def _equal(a: pd.Series, b: pd.Series) -> pd.Series:
    both_null = a.isna().to_numpy() & b.isna().to_numpy()
    with np.errstate(invalid="ignore"):
        eq = (a.astype(object).to_numpy() == b.astype(object).to_numpy())
    eq = np.where(pd.isna(eq), False, eq).astype(bool)
    return pd.Series(both_null | eq, index=a.index)


# --------------------------------------------------------------------------- the commit engine
def compute_new_snapshot(
    mode: str,
    old: pd.DataFrame | None,
    new: pd.DataFrame,
    schema: list[dict],
    key: list[str],
) -> tuple[pd.DataFrame, dict]:
    """Combine the previous snapshot with incoming rows; return (snapshot, change summary)."""
    if mode not in MODES:
        raise ValueError(f"Unknown mode '{mode}'")
    if mode == "merge" and not key:
        raise ValueError("Merge needs a primary key to match records")
    old = old if old is not None else new.iloc[0:0]
    old, new = align(old, new, schema)
    summary = {
        "mode": mode,
        "rows_before": int(len(old)),
        "rows_in_file": int(len(new)),
        "added": 0,
        "updated": 0,
        "unchanged": 0,
        "removed": 0,
        "missing_from_file": 0,
        "duplicates_in_file": 0,
        "duplicates_skipped": 0,
        "samples": {"added": [], "updated": [], "removed": [], "duplicates": []},
    }

    # 1) duplicates inside the incoming file
    if key:
        nk = new[key].isna().any(axis=1)
        if nk.any():
            summary["null_key_rows_dropped"] = int(nk.sum())
            new = new[~nk]
        dup = new.duplicated(subset=key, keep="last")
    else:
        dup = new.duplicated(keep="first")
    summary["duplicates_in_file"] = int(dup.sum())
    summary["samples"]["duplicates"] = ingest.records(new[dup], SAMPLE)
    new = new[~dup].reset_index(drop=True)

    if mode == "create" or (mode == "replace" and old.empty):
        summary["added"] = int(len(new))
        summary["samples"]["added"] = ingest.records(new, SAMPLE)
        result = new
    elif mode == "append":
        if key:
            old_keys = set(_key_tuple(old, key)) if len(old) else set()
            is_dup = _key_tuple(new, key).isin(old_keys) if len(new) else pd.Series([], dtype=bool)
        else:
            old_hash = set(_row_hash(old)) if len(old) else set()
            is_dup = _row_hash(new).isin(old_hash) if len(new) else pd.Series([], dtype=bool)
        is_dup = is_dup.to_numpy() if len(new) else np.array([], dtype=bool)
        summary["duplicates_skipped"] = int(is_dup.sum())
        summary["samples"]["duplicates"] += ingest.records(new[is_dup], SAMPLE)
        added = new[~is_dup]
        summary["added"] = int(len(added))
        summary["unchanged"] = int(len(old))
        summary["samples"]["added"] = ingest.records(added, SAMPLE)
        result = pd.concat([old, added], ignore_index=True)
    else:  # merge / replace with history comparison
        if key:
            ok, nk_ = _key_tuple(old, key), _key_tuple(new, key)
        else:  # no key: compare whole rows
            ok, nk_ = _row_hash(old).astype(str), _row_hash(new).astype(str)
        old_i = old.assign(__k=ok.values).drop_duplicates("__k", keep="last").set_index("__k")
        new_i = new.assign(__k=nk_.values).set_index("__k")
        common = old_i.index.intersection(new_i.index)
        added_idx = new_i.index.difference(old_i.index)
        gone_idx = old_i.index.difference(new_i.index)
        changed_mask = pd.Series(False, index=common)
        updated_samples = []
        if len(common) and key:
            o, n = old_i.loc[common], new_i.loc[common]
            diff_cols = {}
            for c in schema:
                name = c["name"]
                if name in key:
                    continue
                neq = ~_equal(o[name], n[name])
                diff_cols[name] = neq
                changed_mask |= neq
            for k in list(changed_mask[changed_mask].index[:SAMPLE]):
                changes = {
                    c: {"old": ingest._j(o.at[k, c]), "new": ingest._j(n.at[k, c])}
                    for c, m in diff_cols.items() if m.at[k]
                }
                updated_samples.append({"key": {kk: ingest._j(n.at[k, kk]) for kk in key}, "changes": changes})
        summary["added"] = int(len(added_idx))
        summary["updated"] = int(changed_mask.sum())
        summary["unchanged"] = int(len(common) - changed_mask.sum())
        summary["samples"]["added"] = ingest.records(new_i.loc[added_idx].reset_index(drop=True), SAMPLE)
        summary["samples"]["updated"] = updated_samples
        gone = old_i.loc[gone_idx].reset_index(drop=True)
        if mode == "replace":
            summary["removed"] = int(len(gone_idx))
            summary["samples"]["removed"] = ingest.records(gone, SAMPLE)
            result = new_i.reset_index(drop=True)
        else:  # merge = upsert, records absent from the file are kept and reported
            summary["missing_from_file"] = int(len(gone_idx))
            summary["samples"]["removed"] = ingest.records(gone, SAMPLE)
            keep_old = old_i.drop(index=common)
            result = pd.concat([keep_old, new_i], axis=0).reset_index(drop=True)
    cols = [c["name"] for c in schema]
    result = result[cols].reset_index(drop=True)
    summary["rows_after"] = int(len(result))
    return result, summary
