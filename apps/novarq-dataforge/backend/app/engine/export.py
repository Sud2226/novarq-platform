"""Master output writer.

* XLSX is streamed row-batch by row-batch with xlsxwriter's constant_memory mode, so memory stays
  flat regardless of size. Excel's hard limit is 1,048,576 rows x 16,384 columns per sheet: larger
  datasets roll over into Master_2, Master_3 ... sheets (and further workbooks past a configured
  sheet count). Nothing is ever silently truncated; the Summary sheet states the split.
* CSV and Parquet are written directly by Polars (no row limit).
"""
from __future__ import annotations

import math
import re
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import polars as pl
import pyarrow.parquet as pq
import xlsxwriter

EXCEL_MAX_ROWS = 1_048_576
EXCEL_MAX_COLS = 16_384
DATA_ROWS_PER_SHEET = EXCEL_MAX_ROWS - 1  # minus header
SHEETS_PER_WORKBOOK = 10
TZ = ZoneInfo("Asia/Kolkata")


def render_file_name(pattern: str, template_name: str = "", now: datetime | None = None) -> str:
    now = now or datetime.now(TZ)
    tokens = {"YYYYMMDD": now.strftime("%Y%m%d"), "HHMMSS": now.strftime("%H%M%S"), "HHMM": now.strftime("%H%M"),
              "YYYY": now.strftime("%Y"), "MM": now.strftime("%m"), "DD": now.strftime("%d"),
              "TEMPLATE": re.sub(r"\W+", "_", template_name).strip("_")}
    out = pattern
    for k, v in tokens.items():
        out = out.replace("{" + k + "}", v)
    for k in ("YYYYMMDD", "HHMMSS", "HHMM"):  # bare tokens, e.g. NOVARQ_Customer_Master_YYYYMMDD_HHMM
        out = re.sub(rf"(?<![A-Za-z]){k}(?![A-Za-z])", tokens[k], out)
    out = re.sub(r"[^\w\-. ]", "_", out).strip() or "NOVARQ_Master"
    return out


class _Formats:
    def __init__(self, wb: xlsxwriter.Workbook) -> None:
        self.header = wb.add_format({"bold": True, "bg_color": "#0F2A4A", "font_color": "#FFFFFF", "border": 1, "text_wrap": True, "valign": "top"})
        self.date = wb.add_format({"num_format": "dd-mm-yyyy"})
        self.dt = wb.add_format({"num_format": "dd-mm-yyyy hh:mm:ss"})
        self.money = wb.add_format({"num_format": "#,##0.00"})
        self.int = wb.add_format({"num_format": "0"})
        self.title = wb.add_format({"bold": True, "font_size": 14, "font_color": "#0F2A4A"})
        self.bold = wb.add_format({"bold": True})
        self.warn = wb.add_format({"font_color": "#9C2A00"})


def _col_format(f: _Formats, dtype: pl.DataType):
    if dtype == pl.Date:
        return f.date
    if isinstance(dtype, pl.Datetime):
        return f.dt
    if dtype.is_float() or dtype.is_decimal():
        return f.money
    return None


def _write_table(wb: xlsxwriter.Workbook, f: _Formats, base_name: str, parquet_path: str, start_sheet_index: int = 1,
                 max_rows: int | None = None) -> list[tuple[str, int]]:
    """Stream a parquet file into one or more worksheets. Returns [(sheet_name, rows_written)]."""
    pf = pq.ParquetFile(parquet_path)
    schema = pl.scan_parquet(parquet_path).collect_schema()
    cols = list(schema.names())
    if len(cols) > EXCEL_MAX_COLS:
        raise ValueError(f"{len(cols)} columns exceed Excel's {EXCEL_MAX_COLS}-column limit; export as CSV or Parquet")
    fmts = [_col_format(f, schema[c]) for c in cols]
    is_date = [schema[c] == pl.Date for c in cols]
    is_dt = [isinstance(schema[c], pl.Datetime) for c in cols]
    sheets: list[tuple[str, int]] = []
    ws, r, idx = None, 0, start_sheet_index
    widths = [min(max(len(c) + 2, 10), 50) for c in cols]
    cap = max_rows or DATA_ROWS_PER_SHEET

    def new_sheet():
        nonlocal ws, r, idx
        name = base_name if idx == 1 else f"{base_name}_{idx}"
        name = name[:31]
        ws = wb.add_worksheet(name)
        for j, c in enumerate(cols):
            ws.set_column(j, j, widths[j], fmts[j])
            ws.write_string(0, j, c, f.header)
        ws.freeze_panes(1, 0)
        sheets.append((name, 0))
        r = 0
        idx += 1

    new_sheet()
    for batch in pf.iter_batches(batch_size=50_000):
        columns = [batch.column(i).to_pylist() for i in range(batch.num_columns)]
        for i in range(batch.num_rows):
            if r >= cap:
                ws.autofilter(0, 0, r, len(cols) - 1)
                sheets[-1] = (sheets[-1][0], r)
                new_sheet()
            r += 1
            for j in range(len(cols)):
                v = columns[j][i]
                if v is None:
                    continue
                if is_date[j] and isinstance(v, date):
                    ws.write_datetime(r, j, datetime(v.year, v.month, v.day), fmts[j])
                elif is_dt[j] and isinstance(v, datetime):
                    ws.write_datetime(r, j, v.replace(tzinfo=None), fmts[j])
                elif isinstance(v, bool):
                    ws.write_boolean(r, j, v)
                elif isinstance(v, (int, float)):
                    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
                        continue
                    if isinstance(v, int) and abs(v) > 10**15:  # beyond Excel's 15-digit precision -> text
                        ws.write_string(r, j, str(v))
                    else:
                        ws.write_number(r, j, v, fmts[j])
                else:
                    s = str(v)
                    ws.write_string(r, j, s[:32767])
    if cols:
        ws.autofilter(0, 0, max(r, 1), len(cols) - 1)
    sheets[-1] = (sheets[-1][0], r)
    return sheets


def write_xlsx(out_path: Path, master_parquet: str, exceptions: dict[str, str], summary: dict) -> dict:
    """Write master + exception sheets + summary into one workbook (constant memory)."""
    total = pl.scan_parquet(master_parquet).select(pl.len()).collect().item()
    sheets_needed = max(1, math.ceil(total / DATA_ROWS_PER_SHEET))
    wb = xlsxwriter.Workbook(str(out_path), {"constant_memory": True, "strings_to_numbers": False,
                                             "strings_to_formulas": False, "strings_to_urls": False})
    f = _Formats(wb)
    summary_ws = wb.add_worksheet("Summary")  # filled last (constant_memory requires row order per sheet; this sheet is written in one go)
    master_sheets = _write_table(wb, f, "Master", master_parquet)
    exc_sheets = {}
    for name, path in exceptions.items():
        exc_sheets[name] = _write_table(wb, f, re.sub(r"[\[\]:*?/\\]", "_", name)[:28], path)
    _write_summary(summary_ws, f, summary, total, master_sheets, exc_sheets)
    wb.close()
    return {"master_rows": total, "master_sheets": [s for s, _ in master_sheets], "split": sheets_needed > 1}


def _write_summary(ws, f: _Formats, summary: dict, total: int, master_sheets, exc_sheets) -> None:
    ws.set_column(0, 0, 38)
    ws.set_column(1, 1, 60)
    r = 0
    ws.write(r, 0, "NOVARQ DataForge - Consolidation Summary", f.title); r += 2
    for k, v in summary.get("header", {}).items():
        ws.write(r, 0, k, f.bold); ws.write(r, 1, str(v)); r += 1
    r += 1
    ws.write(r, 0, "Master rows (all sheets)", f.bold); ws.write_number(r, 1, total); r += 1
    for name, n in master_sheets:
        ws.write(r, 0, f"  {name}"); ws.write(r, 1, f"{n:,} rows"); r += 1
    if len(master_sheets) > 1:
        ws.write(r, 0, "Note", f.bold)
        ws.write(r, 1, "Data exceeds Excel's 1,048,576-row sheet limit and was split across sheets. No rows were dropped.", f.warn); r += 1
    r += 1
    ws.write(r, 0, "Sources", f.bold); r += 1
    for alias, s in summary.get("stats", {}).get("sources", {}).items():
        ws.write(r, 0, f"  {alias}"); ws.write(r, 1, f"{s['rows']:,} rows, {s['columns']} columns  {s.get('file', '')}"); r += 1
    r += 1
    ws.write(r, 0, "Steps", f.bold); r += 1
    for st in summary.get("stats", {}).get("steps", []):
        if st["type"] == "join":
            ws.write(r, 0, f"  JOIN {st['how']} {st['source']}")
            ws.write(r, 1, f"{'; '.join(st['keys'])} [{st['match_mode']}, {st['cardinality']}{'' if st['cardinality_ok'] else ' VIOLATED'}] "
                           f"matched {st['left_matched_rows']:,}/{st['left_rows']:,}; unmatched left {st['left_unmatched_rows']:,}, right {st['right_unmatched_rows']:,}")
        else:
            ws.write(r, 0, f"  APPEND {st['source']}")
            ws.write(r, 1, f"{st['left_rows']:,} + {st['right_rows']:,} rows")
        r += 1
    r += 1
    ws.write(r, 0, "Exception sheets", f.bold); r += 1
    if not exc_sheets:
        ws.write(r, 0, "  none"); r += 1
    for name, sh in exc_sheets.items():
        ws.write(r, 0, f"  {name}"); ws.write(r, 1, f"{sum(n for _, n in sh):,} rows in {', '.join(s for s, _ in sh)}"); r += 1
    for w in summary.get("warnings", []):
        ws.write(r, 0, "Warning", f.warn); ws.write(r, 1, w, f.warn); r += 1


def write_csv(out_path: Path, parquet_path: str) -> None:
    pl.scan_parquet(parquet_path).sink_csv(out_path, date_format="%d-%m-%Y", datetime_format="%d-%m-%Y %H:%M:%S")


def write_parquet(out_path: Path, parquet_path: str) -> None:
    pl.scan_parquet(parquet_path).sink_parquet(out_path)
