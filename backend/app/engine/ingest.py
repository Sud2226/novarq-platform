"""File ingestion: detect format, discover sheets, materialise every sheet as Parquet.

Design points
* CSV/TSV/TXT are streamed (Polars lazy scan -> sink_parquet); they never sit fully in memory.
* Values from text formats are read as strings first and only promoted to numbers/dates when every
  value fits, so IDs, account numbers and pincodes keep leading zeros.
* Every row carries `__source_row` (the row number as seen in the source file) for traceability in
  exception reports.
* Column names are cleaned (trimmed, de-duplicated, blanks named) and the original is kept.
"""
from __future__ import annotations

import csv
import io
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import fastexcel
import polars as pl

from .profiling import SOURCE_ROW, infer_string_casts, profile_parquet, tidy_numeric_temporal

SUPPORTED = {"xlsx", "xlsm", "xls", "xlsb", "ods", "csv", "tsv", "txt", "json", "jsonl", "ndjson", "xml", "zip"}
NOT_YET = {"pdf": "PDF table extraction is planned for Phase 6"}


class IngestError(Exception):
    pass


@dataclass
class SheetResult:
    name: str
    position: int
    header_row: int
    parquet_path: str
    row_count: int
    columns: list[dict] = field(default_factory=list)


def detect_type(filename: str) -> str:
    ext = Path(filename).suffix.lower().lstrip(".")
    if ext in SUPPORTED:
        return ext
    if ext in NOT_YET:
        raise IngestError(f".{ext} is not supported yet: {NOT_YET[ext]}")
    raise IngestError(f"Unsupported file type '.{ext}'. Supported: {', '.join(sorted(SUPPORTED))}")


def clean_column_names(names: list) -> tuple[list[str], dict[str, str]]:
    out, seen, original = [], Counter(), {}
    for i, raw in enumerate(names):
        n = "" if raw is None else str(raw)
        n = re.sub(r"\s+", " ", n).strip()
        if not n or n.startswith("__UNNAMED__"):
            n = f"Column_{i + 1}"
        if n == SOURCE_ROW:
            n = f"{n}_src"
        base = n
        seen[base] += 1
        if seen[base] > 1:
            n = f"{base}_{seen[base]}"
        out.append(n)
        original[n] = "" if raw is None else str(raw)
    return out, original


def _detect_header_row(raw: pl.DataFrame) -> int:
    """Pick the first row that looks like a header: mostly-filled, all text, no duplicates, and
    followed by data. Handles report-style workbooks with title/blank rows above the table."""
    if raw.height == 0:
        return 0
    counts = [sum(v is not None and str(v).strip() != "" for v in row) for row in raw.iter_rows()]
    widest = max(counts) or 1
    for i, row in enumerate(raw.iter_rows()):
        vals = [str(v).strip() for v in row if v is not None and str(v).strip() != ""]
        if counts[i] >= max(2, int(0.6 * widest)) and len(set(vals)) == len(vals):
            if all(not re.fullmatch(r"-?[\d.,]+", v) for v in vals):
                return i
    return 0


def _finalise(lf: pl.LazyFrame, out_path: Path, infer_text: bool) -> tuple[int, list[str]]:
    schema = lf.collect_schema()
    if infer_text:
        str_cols = [c for c, t in schema.items() if t == pl.String and c != SOURCE_ROW]
        casts = infer_string_casts(lf, str_cols)
        if casts:
            lf = lf.with_columns([e for _, e in casts.values()])
    lf = tidy_numeric_temporal(lf)
    # strip whitespace in remaining string columns, turn "" into null
    schema = lf.collect_schema()
    str_cols = [c for c, t in schema.items() if t == pl.String]
    if str_cols:
        lf = lf.with_columns([
            pl.when(pl.col(c).str.strip_chars() == "").then(None).otherwise(pl.col(c).str.strip_chars()).alias(c)
            for c in str_cols
        ])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(".tmp.parquet")
    lf.sink_parquet(tmp, row_group_size=256_000)
    tmp.replace(out_path)
    rows = pl.scan_parquet(out_path).select(pl.len()).collect().item()
    return int(rows), list(schema.names())


def _sniff_delimiter(path: Path, default: str) -> str:
    with open(path, "rb") as fh:
        head = fh.read(65536).decode("utf-8", errors="replace")
    try:
        return csv.Sniffer().sniff(head, delimiters=",\t|;").delimiter
    except csv.Error:
        return default


def _ensure_utf8(path: Path) -> Path:
    """Polars needs UTF-8. Transcode Windows-1252/Latin-1 exports (common from core banking/ERP)."""
    with open(path, "rb") as fh:
        chunk = fh.read(4 * 1024 * 1024)
    try:
        chunk.decode("utf-8")
        return path
    except UnicodeDecodeError as e:
        if e.start > len(chunk) - 4:  # split multi-byte char at the chunk boundary
            return path
    out = path.with_suffix(path.suffix + ".utf8")
    with open(path, "r", encoding="cp1252", errors="replace", newline="") as src, open(out, "w", encoding="utf-8", newline="") as dst:
        while block := src.read(1 << 20):
            dst.write(block)
    return out


def ingest_delimited(path: Path, out_dir: Path, separator: str | None, file_type: str) -> list[SheetResult]:
    sep = separator or ("\t" if file_type == "tsv" else _sniff_delimiter(path, ","))
    src = _ensure_utf8(path)
    header = pl.read_csv(src, separator=sep, n_rows=0, infer_schema=False, truncate_ragged_lines=True).columns
    names, original = clean_column_names(header)
    lf = pl.scan_csv(src, separator=sep, infer_schema=False, new_columns=names, truncate_ragged_lines=True,
                     row_index_name=SOURCE_ROW, row_index_offset=2, low_memory=False)
    out = out_dir / "sheet_0.parquet"
    rows, _ = _finalise(lf, out, infer_text=True)
    return [SheetResult(name=Path(path).stem, position=0, header_row=0, parquet_path=str(out), row_count=rows,
                        columns=_with_original(profile_parquet(str(out)), original))]


def ingest_excel(path: Path, out_dir: Path, header_rows: dict[str, int] | None = None) -> list[SheetResult]:
    try:
        reader = fastexcel.read_excel(str(path))
    except Exception as e:  # noqa: BLE001
        raise IngestError(f"Could not open workbook: {e}") from e
    results: list[SheetResult] = []
    for pos, sheet_name in enumerate(reader.sheet_names):
        try:
            raw = reader.load_sheet(sheet_name, header_row=None, n_rows=40, dtypes="string").to_polars()
        except Exception:  # noqa: BLE001 - empty / chart sheets
            continue
        if raw.height == 0 or raw.width == 0:
            continue
        hdr = (header_rows or {}).get(sheet_name, _detect_header_row(raw))
        header_vals = list(raw.row(hdr)) if hdr < raw.height else []
        names, original = clean_column_names(header_vals)
        sheet = reader.load_sheet(sheet_name, header_row=None, skip_rows=hdr + 1, schema_sample_rows=None,
                                  dtype_coercion="coerce", column_names=None)
        df = sheet.to_polars()
        if df.width == 0:
            continue
        # align names to the loaded width
        if len(names) < df.width:
            extra, _ = clean_column_names([None] * df.width)
            names = names + extra[len(names):]
        df.columns = names[: df.width]
        df = df.with_row_index(SOURCE_ROW, offset=hdr + 2).with_columns(pl.col(SOURCE_ROW).cast(pl.Int64))
        data_cols = [c for c in df.columns if c != SOURCE_ROW]
        df = df.filter(~pl.all_horizontal([pl.col(c).is_null() for c in data_cols]))
        # Columns Excel typed as text may still be all-numeric text; reuse the safe inference.
        out = out_dir / f"sheet_{pos}.parquet"
        rows, _ = _finalise(df.lazy(), out, infer_text=True)
        results.append(SheetResult(name=sheet_name, position=pos, header_row=hdr, parquet_path=str(out), row_count=rows,
                                   columns=_with_original(profile_parquet(str(out)), original)))
    if not results:
        raise IngestError("Workbook has no worksheets with data")
    return results


def _records_from_json(obj) -> list:
    if isinstance(obj, list):
        return obj
    if isinstance(obj, dict):
        lists = [v for v in obj.values() if isinstance(v, list) and v and isinstance(v[0], dict)]
        if lists:
            return max(lists, key=len)
        return [obj]
    raise IngestError("JSON must contain an array of records")


def ingest_json(path: Path, out_dir: Path, file_type: str) -> list[SheetResult]:
    if file_type in ("jsonl", "ndjson"):
        lf = pl.scan_ndjson(path, infer_schema_length=10000)
        df = lf.collect()
    else:
        with open(path, "rb") as fh:
            records = _records_from_json(json.load(fh))
        df = pl.json_normalize(records, separator=".", infer_schema_length=None)
    return _from_frame(df, out_dir, Path(path).stem)


def ingest_xml(path: Path, out_dir: Path) -> list[SheetResult]:
    # Defused parsing: no entity expansion / external entities (ElementTree does not resolve them).
    tree = ET.parse(path)
    root = tree.getroot()
    # The record element is the most frequent tag among elements that have children.
    counts = Counter(el.tag for el in root.iter() if len(el))
    counts.pop(root.tag, None)
    if not counts:
        raise IngestError("XML has no repeating record elements")
    tag = counts.most_common(1)[0][0]
    records = []
    for el in root.iter(tag):
        rec = {f"@{k}": v for k, v in el.attrib.items()}
        for child in el:
            key = child.tag.split("}")[-1]
            rec[key] = (child.text or "").strip() if not len(child) else ET.tostring(child, encoding="unicode")
        records.append(rec)
    df = pl.DataFrame(records, infer_schema_length=None).with_columns(pl.all().cast(pl.String))
    return _from_frame(df, out_dir, tag.split("}")[-1])


def _from_frame(df: pl.DataFrame, out_dir: Path, name: str) -> list[SheetResult]:
    names, original = clean_column_names(df.columns)
    df.columns = names
    # nested values -> JSON text
    df = df.with_columns([pl.col(c).map_elements(json.dumps, return_dtype=pl.String) if isinstance(df.schema[c], (pl.List, pl.Struct)) else pl.col(c) for c in df.columns])
    df = df.with_row_index(SOURCE_ROW, offset=1).with_columns(pl.col(SOURCE_ROW).cast(pl.Int64))
    out = out_dir / "sheet_0.parquet"
    rows, _ = _finalise(df.lazy(), out, infer_text=True)
    return [SheetResult(name=name, position=0, header_row=0, parquet_path=str(out), row_count=rows,
                        columns=_with_original(profile_parquet(str(out)), original))]


def _with_original(cols: list[dict], original: dict[str, str]) -> list[dict]:
    for c in cols:
        c["original_name"] = original.get(c["name"], c["name"])
    return cols


def ingest_file(path: Path, file_type: str, out_dir: Path, *, separator: str | None = None,
                header_rows: dict[str, int] | None = None) -> list[SheetResult]:
    if file_type in ("csv", "tsv", "txt"):
        return ingest_delimited(path, out_dir, separator, file_type)
    if file_type in ("xlsx", "xlsm", "xls", "xlsb", "ods"):
        return ingest_excel(path, out_dir, header_rows)
    if file_type in ("json", "jsonl", "ndjson"):
        return ingest_json(path, out_dir, file_type)
    if file_type == "xml":
        return ingest_xml(path, out_dir)
    raise IngestError(f"No ingester for {file_type}")


def safe_zip_members(path: Path, max_members: int, max_total_bytes: int) -> list[zipfile.ZipInfo]:
    """List ingestible ZIP members, guarding against zip-slip, zip bombs and nested archives."""
    with zipfile.ZipFile(path) as zf:
        members = []
        total = 0
        for info in zf.infolist():
            if info.is_dir() or info.filename.startswith("__MACOSX/") or Path(info.filename).name.startswith("."):
                continue
            ext = Path(info.filename).suffix.lower().lstrip(".")
            if ext not in SUPPORTED or ext == "zip":
                continue
            if info.file_size and info.compress_size and info.file_size / max(info.compress_size, 1) > 200:
                raise IngestError(f"ZIP member {info.filename} has a suspicious compression ratio")
            total += info.file_size
            members.append(info)
        if len(members) > max_members:
            raise IngestError(f"ZIP has {len(members)} files; limit is {max_members}")
        if total > max_total_bytes:
            raise IngestError("ZIP uncompressed size exceeds the configured limit")
        return members


def extract_member(path: Path, info: zipfile.ZipInfo, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path) as zf, zf.open(info) as src, open(dest, "wb") as dst:
        while chunk := src.read(1 << 20):
            dst.write(chunk)
    return dest
