"""File parsing, type inference, profiling and data-quality checks.

Pipeline: detect format -> read every sheet as raw text -> detect header row ->
clean column names -> infer each column's type -> coerce -> profile/quality.
"""
from __future__ import annotations

import csv
import io
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

PREVIEW_ROWS = 50
CURRENCY_CHARS = "₹$€£¥"
_CURRENCY_RE = re.compile(r"[₹$€£¥]|\b(?:INR|USD|EUR|GBP|Rs\.?)\b", re.I)
_NUM_CLEAN_RE = re.compile(r"[₹$€£¥,\s]|(?:INR|USD|EUR|GBP|Rs\.?)", re.I)
_ID_NAME_RE = re.compile(r"(^id$|_id$|\bid\b|code|number|^no$|_no$|\bno\b|sku|invoice|order\s*#)", re.I)
_DATE_NAME_RE = re.compile(r"date|time|day|month|period|created|updated|_at$|_on$", re.I)
TRUE_SET = {"true", "yes", "y", "t"}
FALSE_SET = {"false", "no", "n", "f"}
NULL_TOKENS = {"", "na", "n/a", "null", "none", "nan", "-", "--", "#n/a", "nil"}


class IngestError(ValueError):
    pass


# --------------------------------------------------------------------------- format & reading
def detect_format(filename: str, head: bytes) -> str:
    if head.startswith(b"PK\x03\x04"):
        return "xlsx"
    if head.startswith(b"\xd0\xcf\x11\xe0"):
        return "xls"
    ext = Path(filename).suffix.lower().lstrip(".")
    if ext in {"csv", "tsv", "txt"}:
        return "tsv" if ext == "tsv" else "csv"
    if ext in {"xlsx", "xlsm", "xls"}:
        raise IngestError(f"File has .{ext} extension but is not a valid Excel workbook")
    # Fallback: looks like text?
    try:
        head.decode("utf-8")
        return "csv"
    except UnicodeDecodeError:
        raise IngestError("Unsupported file type. Upload .xlsx, .xls, .csv or .tsv files.")


def _decode(raw: bytes) -> str:
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise IngestError("Could not decode text file")


def read_raw_sheets(path: Path, fmt: str) -> dict[str, pd.DataFrame]:
    """Return {sheet_name: DataFrame with no header applied, all values as objects}."""
    if fmt in ("csv", "tsv"):
        text = _decode(path.read_bytes())
        if not text.strip():
            raise IngestError("The file is empty")
        if fmt == "tsv":
            sep = "\t"
        else:
            try:
                sep = csv.Sniffer().sniff(text[:20000], delimiters=",;\t|").delimiter
            except csv.Error:
                sep = ","
        df = pd.read_csv(io.StringIO(text), sep=sep, header=None, dtype=str, keep_default_na=False,
                         skip_blank_lines=True, engine="python")
        return {"Sheet1" if fmt == "csv" else "Sheet1": df}
    engine = "openpyxl" if fmt == "xlsx" else "xlrd"
    try:
        sheets = pd.read_excel(path, sheet_name=None, header=None, dtype=object, engine=engine)
    except Exception as exc:  # noqa: BLE001 - surface parser error to user
        raise IngestError(f"Could not read workbook: {exc}") from exc
    return {str(k): v for k, v in sheets.items()}


def _is_blank(v) -> bool:
    if v is None:
        return True
    if isinstance(v, float) and math.isnan(v):
        return True
    return isinstance(v, str) and v.strip().lower() in NULL_TOKENS


def apply_header(raw: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Detect the header row (first mostly-text row among the first 15) and apply it."""
    df = raw.copy()
    mask = df.map(_is_blank)
    df = df.loc[~mask.all(axis=1), ~mask.all(axis=0)]
    if df.empty:
        return pd.DataFrame(), 0
    df = df.reset_index(drop=True)
    width = df.shape[1]
    header_idx = 0
    for i in range(min(15, len(df))):
        row = df.iloc[i]
        filled = [v for v in row if not _is_blank(v)]
        texty = [v for v in filled if isinstance(v, str) and not _looks_numeric(v)]
        if len(filled) >= max(1, 0.6 * width) and len(texty) >= 0.8 * len(filled):
            header_idx = i
            break
    names = clean_names(list(df.iloc[header_idx]))
    body = df.iloc[header_idx + 1:].reset_index(drop=True)
    body.columns = names
    return body, header_idx


def clean_names(values: list) -> list[str]:
    out: list[str] = []
    seen: dict[str, int] = {}
    for i, v in enumerate(values):
        name = "" if _is_blank(v) else re.sub(r"\s+", " ", str(v)).strip()
        if isinstance(v, float) and v.is_integer():
            name = str(int(v))
        if not name:
            name = f"Column {i + 1}"
        name = name[:120]
        key = name.lower()
        if key in seen:
            seen[key] += 1
            name = f"{name} ({seen[key]})"
        else:
            seen[key] = 1
        out.append(name)
    return out


# --------------------------------------------------------------------------- type inference
def _looks_numeric(v: str) -> bool:
    return _parse_number(v) is not None


def _parse_number(v) -> float | None:
    if v is None:
        return None
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float, np.integer, np.floating)):
        f = float(v)
        return None if math.isnan(f) else f
    s = str(v).strip()
    if not s:
        return None
    neg = s.startswith("(") and s.endswith(")")
    if neg:
        s = s[1:-1]
    pct = s.endswith("%")
    if pct:
        s = s[:-1]
    s = _NUM_CLEAN_RE.sub("", s)
    if s.endswith("-"):
        neg, s = True, s[:-1]
    if not re.fullmatch(r"[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?", s):
        return None
    f = float(s)
    if pct:
        f /= 100
    return -f if neg else f


def to_numeric(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s.map(_parse_number), errors="coerce").astype("float64")


def _date_parse(s: pd.Series, dayfirst: bool) -> pd.Series:
    def one(v):
        if isinstance(v, pd.Timestamp):
            return v
        if hasattr(v, "year") and hasattr(v, "month"):
            return pd.Timestamp(v)
        if isinstance(v, (int, float, np.integer, np.floating)):
            return pd.NaT  # bare numbers are not dates
        try:
            return pd.to_datetime(str(v).strip(), dayfirst=dayfirst)
        except (ValueError, OverflowError, TypeError):
            return pd.NaT

    out = s.map(one)
    out = pd.to_datetime(out, errors="coerce", utc=True)
    return out.dt.tz_convert(None)


def to_datetime(s: pd.Series, dayfirst: bool | None = None) -> pd.Series:
    if dayfirst is None:
        dayfirst = _guess_dayfirst(s)
    return _date_parse(s, dayfirst)


def _guess_dayfirst(s: pd.Series) -> bool:
    """Indian/European dd/mm/yyyy is detected when a first component exceeds 12."""
    sample = [str(v) for v in s.dropna().head(500) if isinstance(v, str)]
    first_gt12 = second_gt12 = 0
    for v in sample:
        m = re.match(r"^\s*(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2,4})", v)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            first_gt12 += a > 12
            second_gt12 += b > 12
    return first_gt12 > 0 and second_gt12 == 0


def to_bool(s: pd.Series) -> pd.Series:
    def one(v):
        if isinstance(v, bool):
            return v
        t = str(v).strip().lower()
        if t in TRUE_SET or t == "1":
            return True
        if t in FALSE_SET or t == "0":
            return False
        return None

    return s.map(one).astype("boolean")


@dataclass
class ColumnProfile:
    name: str
    data_type: str  # date | number | integer | boolean | string
    semantic_type: str  # date | currency | numeric | categorical | text | boolean | identifier
    missing: int = 0
    invalid: int = 0
    distinct: int = 0
    stats: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {
            "name": self.name,
            "data_type": self.data_type,
            "semantic_type": self.semantic_type,
            "missing": self.missing,
            "invalid": self.invalid,
            "distinct": self.distinct,
            "stats": self.stats,
        }


def _null_mask(s: pd.Series) -> pd.Series:
    return s.map(_is_blank).astype(bool)


def infer_column(name: str, s: pd.Series) -> tuple[ColumnProfile, pd.Series]:
    nulls = _null_mask(s)
    values = s[~nulls]
    n = len(values)
    prof = ColumnProfile(name=name, data_type="string", semantic_type="text", missing=int(nulls.sum()))
    if n == 0:
        return prof, pd.Series([None] * len(s), index=s.index, dtype="string")

    # Native excel datetimes or date-like strings
    native_dates = values.map(lambda v: isinstance(v, (pd.Timestamp,)) or (hasattr(v, "year") and hasattr(v, "month") and not isinstance(v, str)))
    nums = to_numeric(values)
    num_ok = nums.notna().mean()
    bool_vals = values.map(lambda v: isinstance(v, bool) or str(v).strip().lower() in TRUE_SET | FALSE_SET)

    if bool_vals.mean() >= 0.95 and values.map(lambda v: str(v).strip().lower()).nunique() <= 2:
        out = to_bool(s.where(~nulls, None))
        prof.data_type, prof.semantic_type = "boolean", "boolean"
    elif native_dates.mean() >= 0.9 or (num_ok < 0.5 and _date_ratio(values) >= 0.9):
        out = to_datetime(s.where(~nulls, None))
        prof.data_type, prof.semantic_type = "date", "date"
    elif num_ok >= 0.8:
        out = to_numeric(s.where(~nulls, None))
        is_int = bool(((out.dropna() % 1) == 0).all())
        has_currency = values.astype(str).str.contains(_CURRENCY_RE).mean() >= 0.5 or bool(
            re.search(r"amount|revenue|sales|price|cost|value|profit|salary|income|expense|payment|balance|₹|\$", name, re.I)
        )
        uniq_ratio = out.nunique() / max(1, out.notna().sum())
        if is_int and _ID_NAME_RE.search(name) and uniq_ratio > 0.9:
            prof.data_type, prof.semantic_type = "integer", "identifier"
        else:
            prof.data_type = "integer" if is_int else "number"
            prof.semantic_type = "currency" if has_currency else "numeric"
    else:
        out = s.where(~nulls, None).map(lambda v: None if _is_blank(v) else str(v).strip()).astype("string")
        uniq = out.nunique()
        ratio = uniq / max(1, n)
        if _ID_NAME_RE.search(name) and ratio > 0.9:
            prof.semantic_type = "identifier"
        elif uniq <= 50 or ratio <= 0.5:
            prof.semantic_type = "categorical"
        else:
            prof.semantic_type = "text"
    prof.invalid = int((out.isna() & ~nulls).sum())
    return prof, out


def _date_ratio(values: pd.Series) -> float:
    sample = values.head(300)
    strs = sample.map(lambda v: str(v).strip())
    looks = strs.str.contains(r"\d{1,4}[/\-.]\d{1,2}[/\-.]\d{1,4}|\d{1,2}[\s\-][A-Za-z]{3,9}[\s\-,]+\d{2,4}|[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4}|\d{4}-\d{2}", regex=True)
    if looks.mean() < 0.9:
        return 0.0
    parsed = to_datetime(sample)
    return float(parsed.notna().mean())


def coerce_to(s: pd.Series, data_type: str) -> pd.Series:
    """Coerce a raw column to an existing dataset column's type (used for appends/merges)."""
    nulls = _null_mask(s)
    s = s.where(~nulls, None)
    if data_type == "date":
        return to_datetime(s)
    if data_type in ("number", "integer"):
        return to_numeric(s)
    if data_type == "boolean":
        return to_bool(s)
    return s.map(lambda v: None if _is_blank(v) else str(v).strip()).astype("string")


# --------------------------------------------------------------------------- profile + quality
def column_stats(s: pd.Series, data_type: str) -> dict:
    nn = s.dropna()
    stats: dict = {"non_null": int(nn.shape[0]), "distinct": int(nn.nunique())}
    if nn.empty:
        return stats
    if data_type in ("number", "integer"):
        stats.update(min=_j(nn.min()), max=_j(nn.max()), mean=_j(nn.mean()), sum=_j(nn.sum()))
    elif data_type == "date":
        stats.update(min=nn.min().isoformat(), max=nn.max().isoformat())
    else:
        top = nn.astype(str).value_counts().head(5)
        stats["top_values"] = [{"value": k, "count": int(v)} for k, v in top.items()]
    return stats


def quality_report(df: pd.DataFrame, invalid_by_col: dict[str, int], key: list[str] | None = None) -> dict:
    rows, cols = df.shape
    total = max(1, rows * max(1, cols))
    missing_by_col = {c: int(df[c].isna().sum()) for c in df.columns}
    missing = sum(missing_by_col.values())
    invalid = sum(invalid_by_col.values())
    dup_rows = int(df.duplicated().sum()) if rows else 0
    dup_keys = 0
    null_keys = 0
    if key and all(k in df.columns for k in key) and rows:
        null_keys = int(df[key].isna().any(axis=1).sum())
        dup_keys = int(df.duplicated(subset=key).sum())
    completeness = 1 - missing / total
    validity = 1 - invalid / total
    uniqueness = 1 - (dup_rows / rows if rows else 0)
    score = round(100 * (0.45 * completeness + 0.35 * validity + 0.20 * uniqueness), 1)
    issues = []
    for c, m in missing_by_col.items():
        if m:
            issues.append({"severity": "warning" if m / max(1, rows) < 0.2 else "error", "column": c, "type": "missing_values", "count": m,
                           "message": f"{m} missing value(s) in '{c}'"})
    for c, m in invalid_by_col.items():
        if m:
            issues.append({"severity": "error", "column": c, "type": "invalid_values", "count": m,
                           "message": f"{m} value(s) in '{c}' could not be parsed as the column type"})
    if dup_rows:
        issues.append({"severity": "warning", "column": None, "type": "duplicate_rows", "count": dup_rows,
                       "message": f"{dup_rows} fully duplicated row(s)"})
    if dup_keys:
        issues.append({"severity": "error", "column": ",".join(key or []), "type": "duplicate_keys", "count": dup_keys,
                       "message": f"{dup_keys} duplicate primary-key value(s)"})
    if null_keys:
        issues.append({"severity": "error", "column": ",".join(key or []), "type": "null_keys", "count": null_keys,
                       "message": f"{null_keys} row(s) with an empty primary key"})
    return {
        "score": score,
        "rows": rows,
        "columns": cols,
        "missing_cells": missing,
        "invalid_cells": invalid,
        "duplicate_rows": dup_rows,
        "duplicate_keys": dup_keys,
        "null_keys": null_keys,
        "missing_by_column": missing_by_col,
        "invalid_by_column": invalid_by_col,
        "completeness": round(completeness * 100, 1),
        "validity": round(validity * 100, 1),
        "uniqueness": round(uniqueness * 100, 1),
        "issues": issues,
    }


def suggest_primary_key(df: pd.DataFrame, profiles: list[ColumnProfile]) -> list[str]:
    candidates = []
    for p in profiles:
        if p.data_type in ("number",) or p.semantic_type in ("currency",):
            continue
        s = df[p.name]
        if len(s) and s.notna().all() and s.is_unique:
            score = (2 if p.semantic_type == "identifier" else 0) + (1 if _ID_NAME_RE.search(p.name) else 0)
            candidates.append((score, p.name))
    candidates.sort(key=lambda t: -t[0])
    if candidates and candidates[0][0] > 0:
        return [candidates[0][1]]
    return []


@dataclass
class ParsedSheet:
    name: str
    df: pd.DataFrame  # typed
    profiles: list[ColumnProfile]
    header_row: int
    quality: dict
    suggested_key: list[str]

    def schema(self) -> list[dict]:
        return [{"name": p.name, "data_type": p.data_type, "semantic_type": p.semantic_type} for p in self.profiles]


def parse_sheet(name: str, raw: pd.DataFrame) -> ParsedSheet:
    body, header_idx = apply_header(raw)
    typed = {}
    profiles: list[ColumnProfile] = []
    for col in body.columns:
        prof, series = infer_column(col, body[col])
        typed[col] = series
        profiles.append(prof)
    df = pd.DataFrame(typed, index=body.index).reset_index(drop=True) if typed else pd.DataFrame()
    for p in profiles:
        p.distinct = int(df[p.name].nunique())
        p.stats = column_stats(df[p.name], p.data_type)
    key = suggest_primary_key(df, profiles)
    quality = quality_report(df, {p.name: p.invalid for p in profiles}, key)
    return ParsedSheet(name=name, df=df, profiles=profiles, header_row=header_idx, quality=quality, suggested_key=key)


def parse_file(path: Path, fmt: str) -> list[ParsedSheet]:
    sheets = read_raw_sheets(path, fmt)
    parsed = [parse_sheet(n, raw) for n, raw in sheets.items()]
    parsed = [p for p in parsed if not p.df.empty]
    if not parsed:
        raise IngestError("No tabular data found in the file")
    return parsed


# --------------------------------------------------------------------------- JSON helpers
def _j(v):
    if v is None:
        return None
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating, float)):
        f = float(v)
        return None if math.isnan(f) or math.isinf(f) else (int(f) if f.is_integer() and abs(f) < 2**53 else round(f, 6))
    if isinstance(v, (pd.Timestamp,)):
        return None if pd.isna(v) else v.isoformat()
    if isinstance(v, (np.bool_,)):
        return bool(v)
    if v is pd.NA or v is pd.NaT:
        return None
    if hasattr(v, "isoformat"):
        return v.isoformat()
    return v


def records(df: pd.DataFrame, limit: int | None = PREVIEW_ROWS) -> list[dict]:
    part = df if limit is None else df.head(limit)
    out = []
    for row in part.itertuples(index=False, name=None):
        out.append({c: _j(v) for c, v in zip(part.columns, row)})
    return out
