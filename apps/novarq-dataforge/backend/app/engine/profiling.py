"""Column profiling and semantic type detection (BFSI-aware)."""
from __future__ import annotations

import re

import polars as pl

SEMANTIC_PATTERNS: dict[str, str] = {
    "pan": r"^[A-Z]{5}[0-9]{4}[A-Z]$",
    "ifsc": r"^[A-Z]{4}0[A-Z0-9]{6}$",
    "gstin": r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$",
    "email": r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$",
    "mobile": r"^(\+91[\-\s]?|91|0)?[6-9][0-9]{9}$",
    "aadhaar_masked": r"^(X{4}|x{4}|\*{4})[\s-]?(X{4}|x{4}|\*{4})[\s-]?[0-9]{4}$",
}

# CSV/text values arrive as strings. We only promote a column when *every* non-null value fits,
# and never promote values with leading zeros (account numbers, pincodes, IDs keep their zeros).
_INT = r"^-?(0|[1-9][0-9]{0,17})$"
_DEC = r"^-?(0|[1-9][0-9]*)\.[0-9]+$"
_BOOL = r"^(?i)(true|false|yes|no|y|n)$"
_DATE_FORMATS = [
    ("iso_date", r"^\d{4}-\d{2}-\d{2}$", "%Y-%m-%d"),
    ("dmy_dash", r"^\d{2}-\d{2}-\d{4}$", "%d-%m-%Y"),
    ("dmy_slash", r"^\d{2}/\d{2}/\d{4}$", "%d/%m/%Y"),
    ("dmy_mon", r"^\d{2}-[A-Za-z]{3}-\d{4}$", "%d-%b-%Y"),
]
_DATETIME = (r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(:\d{2})?$", None)


def infer_string_casts(lf: pl.LazyFrame, columns: list[str]) -> dict[str, tuple[str, pl.Expr]]:
    """One full pass over the data computing, per string column, whether all non-null values match
    each candidate pattern. Returns {column: (label, cast_expr)} for columns that can be promoted."""
    if not columns:
        return {}
    aggs: list[pl.Expr] = []
    for c in columns:
        s = pl.col(c).str.strip_chars()
        nn = s.is_not_null() & (s != "")
        aggs.append(nn.sum().alias(f"{c}\x00nn"))
        aggs.append((nn & s.str.contains(_INT)).sum().alias(f"{c}\x00int"))
        aggs.append(s.str.len_chars().max().alias(f"{c}\x00maxlen"))
        aggs.append((nn & (s.str.contains(_INT) | s.str.contains(_DEC))).sum().alias(f"{c}\x00dec"))
        aggs.append((nn & s.str.contains(_BOOL)).sum().alias(f"{c}\x00bool"))
        aggs.append((nn & s.str.contains(_DATETIME[0])).sum().alias(f"{c}\x00dt"))
        for label, rx, _ in _DATE_FORMATS:
            aggs.append((nn & s.str.contains(rx)).sum().alias(f"{c}\x00{label}"))
    stats = lf.select(aggs).collect().row(0, named=True)
    out: dict[str, tuple[str, pl.Expr]] = {}
    for c in columns:
        nn = stats[f"{c}\x00nn"]
        if nn == 0:
            continue
        s = pl.col(c).str.strip_chars()
        # 10+ digit integers are identifiers (mobile, account, Aadhaar-like), keep them as text
        if stats[f"{c}\x00int"] == nn and (stats[f"{c}\x00maxlen"] or 0) >= 10:
            continue
        if stats[f"{c}\x00int"] == nn:
            out[c] = ("integer", s.cast(pl.Int64, strict=False).alias(c))
        elif stats[f"{c}\x00dec"] == nn:
            out[c] = ("decimal", s.cast(pl.Float64, strict=False).alias(c))
        elif stats[f"{c}\x00dt"] == nn:
            out[c] = ("datetime", s.str.replace("T", " ").str.to_datetime(strict=False).alias(c))
        else:
            for label, _, fmt in _DATE_FORMATS:
                if stats[f"{c}\x00{label}"] == nn:
                    out[c] = ("date", s.str.to_date(fmt, strict=False).alias(c))
                    break
            else:
                if stats[f"{c}\x00bool"] == nn:
                    low = s.str.to_lowercase()
                    out[c] = ("boolean", pl.when(low.is_in(["true", "yes", "y"])).then(True)
                              .when(low.is_in(["false", "no", "n"])).then(False).otherwise(None).alias(c))
    return out


def tidy_numeric_temporal(lf: pl.LazyFrame) -> pl.LazyFrame:
    """Excel stores every number as float and every date as datetime. Narrow them when lossless:
    datetimes that are always midnight -> Date; integral floats (not amounts/rates) -> Int64."""
    schema = lf.collect_schema()
    dt_cols = [c for c, t in schema.items() if isinstance(t, pl.Datetime)]
    fl_cols = [c for c, t in schema.items() if t.is_float() and _name_hint(c, "decimal") not in ("currency", "percentage")]
    if not dt_cols and not fl_cols:
        return lf
    checks = [((pl.col(c).dt.time() != pl.time(0)) & pl.col(c).is_not_null()).sum().alias(f"{c}\x00dt") for c in dt_cols]
    checks += [((pl.col(c) != pl.col(c).round(0)) | (pl.col(c).abs() > 2**53)).fill_null(False).sum().alias(f"{c}\x00fl") for c in fl_cols]
    st = lf.select(checks).collect().row(0, named=True)
    exprs = [pl.col(c).cast(pl.Date) for c in dt_cols if st[f"{c}\x00dt"] == 0]
    exprs += [pl.col(c).cast(pl.Int64) for c in fl_cols if st[f"{c}\x00fl"] == 0]
    return lf.with_columns(exprs) if exprs else lf


def _logical_type(dtype: pl.DataType) -> str:
    if dtype.is_integer():
        return "integer"
    if dtype.is_float() or dtype.is_decimal():
        return "decimal"
    if dtype == pl.Boolean:
        return "boolean"
    if dtype == pl.Date:
        return "date"
    if dtype.is_temporal():
        return "datetime"
    return "string"


def profile_parquet(path: str, max_sample: int = 2000) -> list[dict]:
    """Profile a parquet file: dtype, logical/semantic type, nulls, distinct estimate, samples."""
    lf = pl.scan_parquet(path)
    schema = lf.collect_schema()
    cols = [c for c in schema.names() if c != SOURCE_ROW]
    if not cols:
        return []
    agg = lf.select(
        [pl.col(c).null_count().alias(f"{c}\x00nulls") for c in cols]
        + [pl.col(c).approx_n_unique().alias(f"{c}\x00distinct") for c in cols]
    ).collect().row(0, named=True)
    sample = lf.select(cols).head(max_sample).collect()
    result = []
    for c in cols:
        dtype = schema[c]
        logical = _logical_type(dtype)
        semantic = None
        if logical == "string":
            vals = sample[c].drop_nulls().cast(pl.String).str.strip_chars()
            vals = vals.filter(vals != "")
            if len(vals):
                for name, rx in SEMANTIC_PATTERNS.items():
                    if vals.str.contains(rx).mean() >= 0.9:
                        semantic = name
                        break
        if semantic is None:
            semantic = _name_hint(c, logical)
        examples = [str(v) for v in sample[c].drop_nulls().unique(maintain_order=True).head(5).to_list()]
        result.append({
            "name": c,
            "dtype": str(dtype),
            "logical_type": logical,
            "semantic_type": semantic,
            "null_count": int(agg[f"{c}\x00nulls"]),
            "distinct_estimate": int(agg[f"{c}\x00distinct"]),
            "examples": examples,
        })
    return result


def _name_hint(name: str, logical: str) -> str | None:
    n = re.sub(r"[^a-z]", "", name.lower())
    if logical in ("integer", "decimal") and any(k in n for k in ("amount", "amt", "principal", "balance", "emi", "outstanding", "value")):
        return "currency"
    if logical in ("integer", "decimal") and any(k in n for k in ("rate", "pct", "percent", "roi")):
        return "percentage"
    if any(k in n for k in ("accountno", "accountnumber", "acno", "loanaccount")):
        return "account_number"
    if any(k in n for k in ("refno", "reference", "utr", "txnid", "transactionid")):
        return "reference_number"
    return None


SOURCE_ROW = "__source_row"
