"""Safe analytical query engine over dataset snapshots using DuckDB.

Queries are described as JSON specs (dimensions, measures, filters, date range)
and compiled to SQL. Identifiers are validated against the dataset schema and
quoted; all literal values are bound as parameters, so user input never becomes
raw SQL. Calculated measures use a tiny whitelisted expression language.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

import duckdb
import pandas as pd
from pydantic import BaseModel, Field

from . import ingest

AGGS = {
    "sum": "SUM({c})",
    "avg": "AVG({c})",
    "min": "MIN({c})",
    "max": "MAX({c})",
    "count": "COUNT({c})",
    "count_distinct": "COUNT(DISTINCT {c})",
    "median": "MEDIAN({c})",
}
GRAINS = ("hour", "day", "week", "month", "quarter", "year", "fiscal_year", "fiscal_quarter")
OPS = ("eq", "neq", "in", "not_in", "gt", "gte", "lt", "lte", "contains", "between", "is_null", "not_null")
MAX_ROWS = 50_000


class QueryError(ValueError):
    pass


class Dimension(BaseModel):
    column: str
    grain: str | None = None
    alias: str | None = None


class Measure(BaseModel):
    column: str | None = None
    agg: str = "sum"
    expression: str | None = None  # for agg == "expr", e.g. SUM([Revenue]) - SUM([Cost])
    alias: str | None = None


class Filter(BaseModel):
    column: str
    op: str = "eq"
    value: object = None


class DateRange(BaseModel):
    column: str
    start: date | None = None
    end: date | None = None


class Sort(BaseModel):
    field: str
    dir: str = "desc"


class QuerySpec(BaseModel):
    dimensions: list[Dimension] = Field(default_factory=list)
    measures: list[Measure] = Field(default_factory=list)
    columns: list[str] | None = None  # raw (non-aggregated) mode
    filters: list[Filter] = Field(default_factory=list)
    date_range: DateRange | None = None
    sort: list[Sort] = Field(default_factory=list)
    limit: int = 1000
    offset: int = 0
    compare: str | None = None  # previous_period | previous_year (only for un-grouped KPIs)


def q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def measure_alias(m: Measure) -> str:
    if m.alias:
        return m.alias
    if m.agg == "expr":
        return m.expression or "expression"
    if m.agg == "count" and not m.column:
        return "Count"
    return f"{m.agg.replace('_', ' ').title()} of {m.column}"


def dim_alias(d: Dimension) -> str:
    return d.alias or (f"{d.column} ({d.grain.replace('_', ' ')})" if d.grain else d.column)


_TOKEN = re.compile(r"\s*(?:(\[[^\]]+\])|([A-Za-z_]+)|(\d+(?:\.\d+)?)|([+\-*/(),]))")
EXPR_FUNCS = {"SUM", "AVG", "MIN", "MAX", "COUNT", "COUNTD", "ABS", "ROUND", "COALESCE", "NULLIF"}


def compile_expression(expr: str, columns: dict[str, dict]) -> str:
    """Translate a whitelisted formula into SQL. Only [Column] refs, numbers,
    arithmetic and a fixed set of functions are allowed."""
    pos, out = 0, []
    expr = expr.strip()
    if not expr:
        raise QueryError("Empty expression")
    depth = 0
    while pos < len(expr):
        m = _TOKEN.match(expr, pos)
        if not m or m.end() == pos:
            raise QueryError(f"Invalid character in expression near: {expr[pos:pos + 10]!r}")
        col, ident, num, sym = m.groups()
        if col:
            name = col[1:-1]
            if name not in columns:
                raise QueryError(f"Unknown column in expression: {name}")
            out.append(q(name))
        elif ident:
            up = ident.upper()
            if up not in EXPR_FUNCS:
                raise QueryError(f"Function not allowed: {ident}")
            out.append("COUNT(DISTINCT " if up == "COUNTD" else up)
            if up == "COUNTD":
                nxt = _TOKEN.match(expr, m.end())
                if not nxt or nxt.group(4) != "(":
                    raise QueryError("COUNTD must be followed by (")
                pos = nxt.end()
                depth += 1
                continue
        elif num:
            out.append(num)
        else:
            if sym == "(":
                depth += 1
            elif sym == ")":
                depth -= 1
                if depth < 0:
                    raise QueryError("Unbalanced parentheses")
            out.append(sym)
        pos = m.end()
    if depth != 0:
        raise QueryError("Unbalanced parentheses")
    return " ".join(out)


def _dim_sql(d: Dimension, columns: dict[str, dict], fy_start: int) -> str:
    if d.column not in columns:
        raise QueryError(f"Unknown column: {d.column}")
    c = q(d.column)
    if not d.grain:
        return c
    if columns[d.column]["data_type"] != "date":
        raise QueryError(f"Time grain needs a date column; '{d.column}' is not a date")
    if d.grain not in GRAINS:
        raise QueryError(f"Unknown time grain: {d.grain}")
    ts = f"CAST({c} AS TIMESTAMP)"
    if d.grain == "hour":
        return f"strftime(date_trunc('hour', {ts}), '%Y-%m-%d %H:00')"
    if d.grain == "day":
        return f"strftime({ts}, '%Y-%m-%d')"
    if d.grain == "week":
        return f"strftime(date_trunc('week', {ts}), '%Y-%m-%d')"
    if d.grain == "month":
        return f"strftime({ts}, '%Y-%m')"
    if d.grain == "quarter":
        return f"(CAST(year({ts}) AS VARCHAR) || '-Q' || CAST(quarter({ts}) AS VARCHAR))"
    if d.grain == "year":
        return f"CAST(year({ts}) AS VARCHAR)"
    fy = f"(year({ts}) - CASE WHEN month({ts}) < {fy_start} THEN 1 ELSE 0 END)"
    if fy_start == 1:
        label = f"('FY' || CAST({fy} AS VARCHAR))"
    else:
        label = f"('FY' || CAST({fy} AS VARCHAR) || '-' || right(CAST({fy} + 1 AS VARCHAR), 2))"
    if d.grain == "fiscal_year":
        return label
    fq = f"(((month({ts}) - {fy_start} + 12) % 12) // 3 + 1)"
    return f"({label} || ' Q' || CAST({fq} AS VARCHAR))"


def _measure_sql(m: Measure, columns: dict[str, dict]) -> str:
    if m.agg == "expr":
        if not m.expression:
            raise QueryError("Calculated measure needs an expression")
        return compile_expression(m.expression, columns)
    if m.agg not in AGGS:
        raise QueryError(f"Unknown aggregation: {m.agg}")
    if m.agg == "count" and not m.column:
        return "COUNT(*)"
    if not m.column or m.column not in columns:
        raise QueryError(f"Unknown column: {m.column}")
    if m.agg in ("sum", "avg", "median") and columns[m.column]["data_type"] not in ("number", "integer"):
        raise QueryError(f"'{m.agg}' needs a numeric column; '{m.column}' is {columns[m.column]['data_type']}")
    return AGGS[m.agg].format(c=q(m.column))


def _filter_sql(f: Filter, columns: dict[str, dict], params: list) -> str:
    if f.column not in columns:
        raise QueryError(f"Unknown filter column: {f.column}")
    if f.op not in OPS:
        raise QueryError(f"Unknown filter operator: {f.op}")
    c = q(f.column)
    dt = columns[f.column]["data_type"]

    def conv(v):
        if v is None:
            return None
        if dt in ("number", "integer"):
            try:
                return float(v)
            except (TypeError, ValueError):
                raise QueryError(f"Filter value for '{f.column}' must be numeric")
        if dt == "date":
            return pd.Timestamp(v).to_pydatetime()
        if dt == "boolean":
            return v if isinstance(v, bool) else str(v).lower() in ("true", "1", "yes")
        return str(v)

    if f.op == "is_null":
        return f"{c} IS NULL"
    if f.op == "not_null":
        return f"{c} IS NOT NULL"
    if f.op in ("in", "not_in"):
        vals = f.value if isinstance(f.value, list) else [f.value]
        if not vals:
            return "TRUE" if f.op == "not_in" else "FALSE"
        params.extend(conv(v) for v in vals)
        ph = ", ".join("?" * len(vals))
        return f"{c} {'NOT ' if f.op == 'not_in' else ''}IN ({ph})"
    if f.op == "between":
        if not isinstance(f.value, list) or len(f.value) != 2:
            raise QueryError("'between' needs [low, high]")
        params.extend([conv(f.value[0]), conv(f.value[1])])
        return f"{c} BETWEEN ? AND ?"
    if f.op == "contains":
        params.append(f"%{f.value}%")
        return f"CAST({c} AS VARCHAR) ILIKE ?"
    sym = {"eq": "=", "neq": "<>", "gt": ">", "gte": ">=", "lt": "<", "lte": "<="}[f.op]
    if f.value is None:
        return f"{c} IS {'NOT ' if f.op == 'neq' else ''}NULL"
    params.append(conv(f.value))
    return f"{c} {sym} ?"


def _where(spec: QuerySpec, columns: dict[str, dict], params: list, date_range: DateRange | None) -> str:
    clauses = [_filter_sql(f, columns, params) for f in spec.filters]
    if date_range and (date_range.start or date_range.end):
        if date_range.column not in columns or columns[date_range.column]["data_type"] != "date":
            raise QueryError(f"Date filter column '{date_range.column}' is not a date column")
        c = q(date_range.column)
        if date_range.start:
            clauses.append(f"{c} >= ?")
            params.append(datetime.combine(date_range.start, datetime.min.time()))
        if date_range.end:
            clauses.append(f"{c} < ?")
            params.append(datetime.combine(date_range.end + timedelta(days=1), datetime.min.time()))
    return (" WHERE " + " AND ".join(clauses)) if clauses else ""


def build_sql(spec: QuerySpec, path: str, columns: dict[str, dict], fy_start: int = 4,
              date_range: DateRange | None = None) -> tuple[str, list, list[str]]:
    params: list = [path]
    src = "read_parquet(?)"
    limit = max(1, min(spec.limit, MAX_ROWS))
    if not spec.measures and not spec.dimensions:
        cols = spec.columns or list(columns)
        for c in cols:
            if c not in columns:
                raise QueryError(f"Unknown column: {c}")
        where = _where(spec, columns, params, date_range)
        order = _order(spec, cols)
        sql = f"SELECT {', '.join(q(c) for c in cols)} FROM {src}{where}{order} LIMIT {limit} OFFSET {max(0, spec.offset)}"
        return sql, params, cols
    select, names, groups = [], [], []
    for i, d in enumerate(spec.dimensions):
        expr = _dim_sql(d, columns, fy_start)
        alias = dim_alias(d)
        select.append(f"{expr} AS {q(alias)}")
        names.append(alias)
        groups.append(str(i + 1))
    for m in spec.measures:
        expr = _measure_sql(m, columns)
        alias = measure_alias(m)
        select.append(f"{expr} AS {q(alias)}")
        names.append(alias)
    where = _where(spec, columns, params, date_range)
    group = f" GROUP BY {', '.join(groups)}" if groups else ""
    order = _order(spec, names)
    if not order and spec.dimensions:
        first = spec.dimensions[0]
        order = f" ORDER BY 1 ASC" if first.grain else (f" ORDER BY {len(spec.dimensions) + 1} DESC" if spec.measures else " ORDER BY 1")
    sql = f"SELECT {', '.join(select)} FROM {src}{where}{group}{order} LIMIT {limit}"
    return sql, params, names


def _order(spec: QuerySpec, names: list[str]) -> str:
    parts = []
    for s in spec.sort:
        if s.field not in names:
            raise QueryError(f"Cannot sort by unknown field: {s.field}")
        parts.append(f"{q(s.field)} {'ASC' if s.dir.lower() == 'asc' else 'DESC'} NULLS LAST")
    return (" ORDER BY " + ", ".join(parts)) if parts else ""


def _shift(dr: DateRange, how: str) -> DateRange:
    if not dr.start or not dr.end:
        raise QueryError("Comparison needs a closed date range")
    if how == "previous_year":
        try:
            return DateRange(column=dr.column, start=dr.start.replace(year=dr.start.year - 1), end=dr.end.replace(year=dr.end.year - 1))
        except ValueError:  # 29 Feb
            return DateRange(column=dr.column, start=dr.start - timedelta(days=365), end=dr.end - timedelta(days=365))
    span = (dr.end - dr.start).days + 1
    return DateRange(column=dr.column, start=dr.start - timedelta(days=span), end=dr.end - timedelta(days=span))


def execute(spec: QuerySpec, path: str, schema: list[dict], fy_start: int = 4) -> dict:
    columns = {c["name"]: c for c in schema}
    sql, params, names = build_sql(spec, path, columns, fy_start, spec.date_range)
    con = duckdb.connect(database=":memory:")
    try:
        try:
            df = con.execute(sql, params).fetch_df()
        except duckdb.Error as exc:
            raise QueryError(f"Query failed: {exc}") from exc
        df.columns = names
        result = {"columns": _col_meta(names, spec, columns), "rows": ingest.records(df, None), "row_count": int(len(df))}
        if spec.compare and spec.date_range and not spec.dimensions and spec.measures:
            prev_range = _shift(spec.date_range, spec.compare)
            sql2, params2, _ = build_sql(spec, path, columns, fy_start, prev_range)
            prev = con.execute(sql2, params2).fetch_df()
            prev.columns = names
            result["previous"] = ingest.records(prev, None)
            result["previous_range"] = {"start": prev_range.start.isoformat(), "end": prev_range.end.isoformat()}
        if not spec.measures and not spec.dimensions:
            params3: list = [path]
            where = _where(spec, columns, params3, spec.date_range)
            result["total_rows"] = int(con.execute(f"SELECT COUNT(*) FROM read_parquet(?){where}", params3).fetchone()[0])
        result["sql"] = sql
        return result
    finally:
        con.close()


def _col_meta(names: list[str], spec: QuerySpec, columns: dict[str, dict]) -> list[dict]:
    meta = []
    dims = {dim_alias(d): d for d in spec.dimensions}
    meas = {measure_alias(m): m for m in spec.measures}
    for n in names:
        if n in dims:
            d = dims[n]
            meta.append({"name": n, "role": "dimension", "source": d.column, "data_type": "string" if d.grain else columns[d.column]["data_type"], "grain": d.grain})
        elif n in meas:
            m = meas[n]
            sem = columns.get(m.column or "", {}).get("semantic_type") if m.agg not in ("count", "count_distinct") else "numeric"
            meta.append({"name": n, "role": "measure", "source": m.column, "data_type": "number", "agg": m.agg, "semantic_type": sem or "numeric"})
        else:
            c = columns[n]
            meta.append({"name": n, "role": "column", "source": n, "data_type": c["data_type"], "semantic_type": c["semantic_type"]})
    return meta


def distinct_values(path: str, column: str, schema: list[dict], limit: int = 200, search: str | None = None) -> list:
    columns = {c["name"]: c for c in schema}
    if column not in columns:
        raise QueryError(f"Unknown column: {column}")
    params: list = [path]
    where = ""
    if search:
        where = f" WHERE CAST({q(column)} AS VARCHAR) ILIKE ?"
        params.append(f"%{search}%")
    sql = f"SELECT {q(column)} AS v, COUNT(*) AS n FROM read_parquet(?){where} GROUP BY 1 ORDER BY 2 DESC LIMIT {int(limit)}"
    con = duckdb.connect(":memory:")
    try:
        rows = con.execute(sql, params).fetchall()
    finally:
        con.close()
    return [{"value": ingest._j(v), "count": n} for v, n in rows]
