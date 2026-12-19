"""Widget -> query translation and automatic dashboard generation."""
from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field

from . import query as qe

DATALESS = {"text", "image"}
WIDGET_TYPES = {
    "kpi", "bar", "hbar", "column", "line", "area", "pie", "donut", "stacked_bar", "stacked_area", "scatter", "funnel",
    "waterfall", "heatmap", "gauge", "progress", "table", "pivot", "text", "image",
}


class RuntimeFilter(BaseModel):
    column: str
    op: str = "eq"
    value: object = None
    dataset_id: str | None = None  # restrict to one dataset; None = any dataset that has the column


class RuntimeDateRange(BaseModel):
    start: date | None = None
    end: date | None = None


class Runtime(BaseModel):
    date_range: RuntimeDateRange | None = None
    filters: list[RuntimeFilter] = Field(default_factory=list)


def build_spec(widget_type: str, config: dict, schema: list[dict], runtime: Runtime | None) -> qe.QuerySpec:
    cols = {c["name"]: c for c in schema}
    dims = [qe.Dimension(**d) for d in config.get("dimensions") or [] if d.get("column")]
    measures = [qe.Measure(**m) for m in config.get("measures") or [] if m.get("column") or m.get("agg") in ("count", "expr", "calc")]
    filters = [qe.Filter(**f) for f in config.get("filters") or [] if f.get("column")]
    sort = [qe.Sort(**s) for s in config.get("sort") or [] if s.get("field")]
    limit = int(config.get("limit") or (1 if widget_type in ("kpi", "gauge", "progress") else 500))
    raw_columns = config.get("columns") or None

    if widget_type in ("kpi", "gauge", "progress"):
        dims = []
        measures = measures[:1]
        if not measures:
            raise qe.QueryError("Choose a measure for this widget")
    elif widget_type in ("table",):
        if not dims and not measures:
            raw_columns = [c for c in (raw_columns or list(cols)) if c in cols]
    else:
        if not dims:
            raise qe.QueryError("Choose a dimension (what to group by)")
        if not measures:
            raise qe.QueryError("Choose a measure (what to calculate)")

    date_col = config.get("date_column")
    if not date_col or date_col not in cols:
        date_col = next((c["name"] for c in schema if c["data_type"] == "date"), None)
    date_range = None
    compare = None
    if runtime:
        for f in runtime.filters:
            if f.column in cols and (not f.dataset_id or f.dataset_id == config.get("dataset_id")):
                filters.append(qe.Filter(column=f.column, op=f.op, value=f.value))
        if runtime.date_range and date_col and (runtime.date_range.start or runtime.date_range.end):
            date_range = qe.DateRange(column=date_col, start=runtime.date_range.start, end=runtime.date_range.end)
            if widget_type == "kpi" and config.get("compare") in ("previous_period", "previous_year") and date_range.start and date_range.end:
                compare = config["compare"]
    return qe.QuerySpec(dimensions=dims, measures=measures, columns=raw_columns, filters=filters, date_range=date_range,
                        sort=sort, limit=limit, compare=compare)


# --------------------------------------------------------------------------- auto dashboards
def auto_dashboard(dataset_id: str, name: str, schema: list[dict]) -> list[dict]:
    """Generate a sensible starter dashboard for a dataset."""
    import re

    def rank_measure(c: dict) -> int:
        n = c["name"].lower()
        if re.search(r"revenue|sales|amount|total|turnover|income|profit|value|net", n):
            return 0
        if re.search(r"price|rate|discount|percent|pct|%|ratio|margin", n):
            return 9  # unit-level values are not meaningful to sum
        return 3

    dates = [c for c in schema if c["data_type"] == "date"]
    nums = [c for c in schema if c["data_type"] in ("number", "integer") and c["semantic_type"] != "identifier"]
    nums.sort(key=rank_measure)
    money = [c for c in nums if c["semantic_type"] == "currency" and rank_measure(c) < 9]
    nums = [c for c in nums if rank_measure(c) < 9] or nums
    # good grouping columns: categorical, not ID-like, 2..30 distinct values (fewest first)
    id_like = re.compile(r"(^id$|_id$|\bid\b|code|sku|number|^no$)", re.I)
    cats = [c for c in schema if c["semantic_type"] == "categorical" and not id_like.search(c["name"]) and (c.get("distinct") or 0) != 1]
    cats.sort(key=lambda c: (not (2 <= (c.get("distinct") or 10) <= 30), c.get("distinct") or 10))
    ids = [c for c in schema if c["semantic_type"] == "identifier"]
    primary = (money or nums or [None])[0]
    widgets: list[dict] = []
    base = {"dataset_id": dataset_id}

    def add(t, title, cfg, w, h):
        widgets.append({"widget_type": t, "title": title, "dataset_id": dataset_id, "config": {**base, **cfg}, "layout": {"w": w, "h": h}})

    kpi_measures = (money + [c for c in nums if c not in money])[:3]
    for c in kpi_measures:
        add("kpi", f"Total {c['name']}", {"measures": [{"column": c["name"], "agg": "sum"}], "compare": "previous_period",
                                          "format": "currency" if c["semantic_type"] == "currency" else "number"}, 3, 2)
    add("kpi", f"{ids[0]['name']} count" if ids else "Records", {"measures": [{"column": ids[0]["name"], "agg": "count_distinct"}] if ids else [{"agg": "count"}],
                                                                 "compare": "previous_period", "format": "number"}, 3, 2)
    m = [{"column": primary["name"], "agg": "sum"}] if primary else [{"agg": "count"}]
    if dates:
        add("area" if primary else "line", f"{m[0].get('column') or 'Records'} trend by month",
            {"dimensions": [{"column": dates[0]["name"], "grain": "month"}], "measures": m, "date_column": dates[0]["name"]}, 8, 4)
    if cats:
        add("donut", f"Share by {cats[0]['name']}", {"dimensions": [{"column": cats[0]["name"]}], "measures": m, "limit": 8}, 4, 4)
    if len(cats) > 1:
        add("bar", f"Top {cats[1]['name']}", {"dimensions": [{"column": cats[1]["name"]}], "measures": m, "limit": 10}, 6, 4)
    if cats and dates:
        add("stacked_bar", f"{cats[0]['name']} by quarter", {"dimensions": [{"column": dates[0]["name"], "grain": "quarter"}, {"column": cats[0]["name"]}], "measures": m}, 6, 4)
    if len(cats) > 1:
        add("heatmap", f"{cats[0]['name']} × {cats[1]['name']}", {"dimensions": [{"column": cats[0]["name"]}, {"column": cats[1]["name"]}], "measures": m}, 6, 4)
    add("table", f"{name} records", {"limit": 200}, 12 if len(widgets) % 2 == 0 else 6, 5)

    # pack layout left-to-right on a 12 column grid
    x = y = row_h = 0
    for i, wd in enumerate(widgets):
        w, h = wd["layout"]["w"], wd["layout"]["h"]
        if x + w > 12:
            x, y, row_h = 0, y + row_h, 0
        wd["layout"] = {"x": x, "y": y, "w": w, "h": h}
        wd["position"] = i
        x += w
        row_h = max(row_h, h)
    return widgets
