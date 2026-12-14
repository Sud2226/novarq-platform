import io
from datetime import datetime, timezone

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, require
from ..models import CalculatedField, Dashboard, DashboardFilter, DashboardWidget, Dataset, DatasetVersion, Organization, User
from ..services import pdf_report
from ..services import query as qe
from ..services import widgets as ws

router = APIRouter(prefix="/api", tags=["dashboards"])

DEPARTMENTS = ["General", "CEO", "Finance", "Sales", "Operations", "HR", "Marketing", "Procurement", "Inventory"]


class WidgetIn(BaseModel):
    id: str | None = None
    page_index: int = 0
    widget_type: str
    title: str = ""
    description: str = ""
    dataset_id: str | None = None
    config: dict = Field(default_factory=dict)
    layout: dict = Field(default_factory=dict)


class FilterIn(BaseModel):
    filter_type: str = Field(pattern="^(date|category)$")
    dataset_id: str | None = None
    column: str | None = None
    config: dict = Field(default_factory=dict)


class DashboardIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    department: str = "General"
    pages: list[str] = Field(default_factory=lambda: ["Page 1"])
    settings: dict = Field(default_factory=dict)
    is_published: bool = False
    widgets: list[WidgetIn] = Field(default_factory=list)
    filters: list[FilterIn] = Field(default_factory=list)


def _dash(db: Session, user: User, dashboard_id: str) -> Dashboard:
    d = db.get(Dashboard, dashboard_id)
    if not d or d.org_id != user.org_id:
        raise HTTPException(404, "Dashboard not found")
    return d


def dash_out(d: Dashboard, full: bool = True) -> dict:
    out = {
        "id": d.id, "name": d.name, "description": d.description, "department": d.department, "pages": d.pages,
        "settings": d.settings, "is_published": d.is_published, "created_at": d.created_at, "updated_at": d.updated_at,
        "widget_count": len(d.widgets),
        "dataset_ids": sorted({w.dataset_id for w in d.widgets if w.dataset_id}),
    }
    if full:
        out["widgets"] = [
            {"id": w.id, "page_index": w.page_index, "widget_type": w.widget_type, "title": w.title, "description": w.description,
             "dataset_id": w.dataset_id, "config": w.config, "layout": w.layout}
            for w in d.widgets
        ]
        out["filters"] = [{"id": f.id, "filter_type": f.filter_type, "dataset_id": f.dataset_id, "column": f.column, "config": f.config} for f in d.filters]
    return out


def _check_widgets(db: Session, user: User, body: DashboardIn) -> None:
    ds_ids = {w.dataset_id for w in body.widgets if w.dataset_id} | {f.dataset_id for f in body.filters if f.dataset_id}
    if ds_ids:
        found = set(db.scalars(select(Dataset.id).where(Dataset.id.in_(ds_ids), Dataset.org_id == user.org_id)).all())
        missing = ds_ids - found
        if missing:
            raise HTTPException(400, "Widget refers to an unknown dataset")
    for w in body.widgets:
        if w.widget_type not in ws.WIDGET_TYPES:
            raise HTTPException(400, f"Unknown widget type: {w.widget_type}")
        if w.page_index < 0 or w.page_index >= max(1, len(body.pages)):
            raise HTTPException(400, "Widget page does not exist")


def _apply(db: Session, d: Dashboard, body: DashboardIn, org_id: str) -> None:
    d.name, d.description, d.department = body.name, body.description, body.department
    d.pages, d.settings, d.is_published = body.pages or ["Page 1"], body.settings, body.is_published
    d.widgets.clear()
    d.filters.clear()
    db.flush()
    for i, w in enumerate(body.widgets):
        d.widgets.append(DashboardWidget(org_id=org_id, page_index=w.page_index, position=i, widget_type=w.widget_type, title=w.title,
                                         description=w.description, dataset_id=w.dataset_id or w.config.get("dataset_id"), config=w.config, layout=w.layout))
    for f in body.filters:
        d.filters.append(DashboardFilter(org_id=org_id, filter_type=f.filter_type, dataset_id=f.dataset_id, column=f.column, config=f.config))


@router.get("/dashboards")
def list_dashboards(user: User = Depends(require("dashboards.view")), db: Session = Depends(get_db)):
    rows = db.scalars(select(Dashboard).where(Dashboard.org_id == user.org_id).order_by(Dashboard.updated_at.desc())).all()
    return [dash_out(d, full=False) for d in rows]


@router.post("/dashboards", status_code=201)
def create_dashboard(body: DashboardIn, request: Request, user: User = Depends(require("dashboards.edit")), db: Session = Depends(get_db)):
    _check_widgets(db, user, body)
    d = Dashboard(org_id=user.org_id, created_by=user.id, name=body.name)
    db.add(d)
    db.flush()
    _apply(db, d, body, user.org_id)
    audit(db, user, "dashboard.created", "dashboard", d.id, {"name": d.name}, request)
    db.commit()
    db.refresh(d)
    return dash_out(d)


class GenerateIn(BaseModel):
    dataset_id: str
    name: str | None = None
    department: str = "General"


@router.post("/dashboards/generate", status_code=201)
def generate_dashboard(body: GenerateIn, request: Request, user: User = Depends(require("dashboards.edit")), db: Session = Depends(get_db)):
    ds = db.get(Dataset, body.dataset_id)
    if not ds or ds.org_id != user.org_id:
        raise HTTPException(404, "Dataset not found")
    schema = [{"name": c.name, "data_type": c.data_type, "semantic_type": c.semantic_type, "distinct": (c.stats or {}).get("distinct")} for c in ds.columns]
    widgets = ws.auto_dashboard(ds.id, ds.name, schema)
    d = Dashboard(org_id=user.org_id, created_by=user.id, name=body.name or f"{ds.name} overview", department=body.department,
                  description=f"Auto-generated from {ds.name}", pages=["Overview"], settings={"date_preset": "all"})
    db.add(d)
    db.flush()
    for w in widgets:
        d.widgets.append(DashboardWidget(org_id=user.org_id, page_index=0, position=w["position"], widget_type=w["widget_type"], title=w["title"],
                                         dataset_id=ds.id, config=w["config"], layout=w["layout"]))
    audit(db, user, "dashboard.generated", "dashboard", d.id, {"dataset": ds.name}, request)
    db.commit()
    db.refresh(d)
    return dash_out(d)


@router.get("/dashboards/{dashboard_id}")
def get_dashboard(dashboard_id: str, user: User = Depends(require("dashboards.view")), db: Session = Depends(get_db)):
    return dash_out(_dash(db, user, dashboard_id))


@router.put("/dashboards/{dashboard_id}")
def save_dashboard(dashboard_id: str, body: DashboardIn, request: Request, user: User = Depends(require("dashboards.edit")), db: Session = Depends(get_db)):
    d = _dash(db, user, dashboard_id)
    _check_widgets(db, user, body)
    _apply(db, d, body, user.org_id)
    d.updated_at = datetime.now(timezone.utc)
    audit(db, user, "dashboard.saved", "dashboard", d.id, {"widgets": len(body.widgets), "pages": len(body.pages)}, request)
    db.commit()
    db.refresh(d)
    return dash_out(d)


@router.post("/dashboards/{dashboard_id}/duplicate", status_code=201)
def duplicate_dashboard(dashboard_id: str, request: Request, user: User = Depends(require("dashboards.edit")), db: Session = Depends(get_db)):
    src = _dash(db, user, dashboard_id)
    body = DashboardIn(**{**dash_out(src), "name": f"{src.name} (copy)", "is_published": False,
                          "widgets": [WidgetIn(**{**w, "id": None}) for w in dash_out(src)["widgets"]]})
    d = Dashboard(org_id=user.org_id, created_by=user.id, name=body.name)
    db.add(d)
    db.flush()
    _apply(db, d, body, user.org_id)
    audit(db, user, "dashboard.duplicated", "dashboard", d.id, {"from": src.id}, request)
    db.commit()
    db.refresh(d)
    return dash_out(d)


@router.delete("/dashboards/{dashboard_id}", status_code=204)
def delete_dashboard(dashboard_id: str, request: Request, user: User = Depends(require("dashboards.delete")), db: Session = Depends(get_db)):
    d = _dash(db, user, dashboard_id)
    audit(db, user, "dashboard.deleted", "dashboard", d.id, {"name": d.name}, request)
    db.delete(d)
    db.commit()


# --------------------------------------------------------------------------- widget data
class WidgetDataIn(BaseModel):
    widget_type: str
    config: dict = Field(default_factory=dict)
    runtime: ws.Runtime | None = None


def _calcs(db: Session, dataset_id: str) -> dict[str, str]:
    return {c.name: c.expression for c in db.scalars(select(CalculatedField).where(CalculatedField.dataset_id == dataset_id)).all()}


def widget_data(db: Session, user: User, widget_type: str, config: dict, runtime: ws.Runtime | None, fy: int) -> dict:
    if widget_type in ws.DATALESS:
        return {"columns": [], "rows": []}
    ds_id = config.get("dataset_id")
    if not ds_id:
        raise qe.QueryError("Choose a dataset for this widget")
    ds = db.get(Dataset, ds_id)
    if not ds or ds.org_id != user.org_id:
        raise qe.QueryError("Dataset not found")
    if not ds.current_version:
        raise qe.QueryError("Dataset has no data yet")
    dv = db.scalar(select(DatasetVersion).where(DatasetVersion.dataset_id == ds.id, DatasetVersion.version == ds.current_version))
    spec = ws.build_spec(widget_type, config, dv.schema, runtime)
    calcs = _calcs(db, ds.id)
    for m in spec.measures:
        if m.agg == "calc":
            if m.column not in calcs:
                raise qe.QueryError(f"Unknown calculated field: {m.column}")
            m.agg, m.expression, m.alias = "expr", calcs[m.column], m.alias or m.column
    res = qe.execute(spec, dv.storage_path, dv.schema, fy)
    res["dataset_version"] = dv.version
    res["dataset_name"] = ds.name
    res["last_synced_at"] = ds.last_synced_at
    return res


@router.post("/widget-data")
def post_widget_data(body: WidgetDataIn, user: User = Depends(require("dashboards.view")), db: Session = Depends(get_db)):
    fy = db.get(Organization, user.org_id).fiscal_year_start_month
    try:
        return widget_data(db, user, body.widget_type, body.config, body.runtime, fy)
    except qe.QueryError as exc:
        raise HTTPException(400, str(exc))


# --------------------------------------------------------------------------- exports
class ExportIn(BaseModel):
    runtime: ws.Runtime | None = None
    page_index: int | None = None


def _collect(db: Session, user: User, d: Dashboard, body: ExportIn) -> list[tuple[DashboardWidget, dict | None, str | None]]:
    fy = db.get(Organization, user.org_id).fiscal_year_start_month
    out = []
    for w in d.widgets:
        if body.page_index is not None and w.page_index != body.page_index:
            continue
        if w.widget_type in ws.DATALESS:
            out.append((w, None, None))
            continue
        try:
            out.append((w, widget_data(db, user, w.widget_type, w.config, body.runtime, fy), None))
        except qe.QueryError as exc:
            out.append((w, None, str(exc)))
    return out


def _filters_text(body: ExportIn) -> str:
    parts = []
    rt = body.runtime
    if rt and rt.date_range and (rt.date_range.start or rt.date_range.end):
        parts.append(f"Date: {rt.date_range.start or '…'} to {rt.date_range.end or '…'}")
    for f in (rt.filters if rt else []):
        parts.append(f"{f.column} {f.op} {f.value}")
    return "; ".join(parts) or "No filters"


@router.post("/dashboards/{dashboard_id}/export/xlsx")
def export_xlsx(dashboard_id: str, body: ExportIn, request: Request, user: User = Depends(require("exports.run")), db: Session = Depends(get_db)):
    d = _dash(db, user, dashboard_id)
    items = _collect(db, user, d, body)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        summary = [["Dashboard", d.name], ["Department", d.department], ["Generated", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")],
                   ["Filters", _filters_text(body)], [], ["Widget", "Type", "Rows / value"]]
        for w, res, err in items:
            if res is None:
                summary.append([w.title, w.widget_type, err or "-"])
            elif w.widget_type in ("kpi", "gauge", "progress") and res["rows"]:
                summary.append([w.title, w.widget_type, next(iter(res["rows"][0].values()))])
            else:
                summary.append([w.title, w.widget_type, res["row_count"]])
        pd.DataFrame(summary).to_excel(xw, sheet_name="Summary", index=False, header=False)
        used = {"Summary"}
        for i, (w, res, _) in enumerate(items):
            if not res or not res["rows"]:
                continue
            base = "".join(ch for ch in (w.title or w.widget_type) if ch not in "[]:*?/\\")[:28] or f"Widget {i + 1}"
            name, n = base, 1
            while name in used:
                n += 1
                name = f"{base[:25]} {n}"
            used.add(name)
            pd.DataFrame(res["rows"], columns=[c["name"] for c in res["columns"]]).to_excel(xw, sheet_name=name, index=False)
        for sheet in xw.book.worksheets:
            for col in sheet.columns:
                width = max(len(str(c.value or "")) for c in col[:200])
                sheet.column_dimensions[col[0].column_letter].width = min(60, max(10, width + 2))
    buf.seek(0)
    audit(db, user, "dashboard.exported", "dashboard", d.id, {"format": "xlsx"}, request)
    db.commit()
    fname = d.name.replace(" ", "_")
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="{fname}.xlsx"'})


@router.post("/dashboards/{dashboard_id}/export/pdf")
def export_pdf(dashboard_id: str, body: ExportIn, request: Request, user: User = Depends(require("exports.run")), db: Session = Depends(get_db)):
    d = _dash(db, user, dashboard_id)
    items = _collect(db, user, d, body)
    org = db.get(Organization, user.org_id)
    data = pdf_report.render(d, items, _filters_text(body), org.name, org.currency)
    audit(db, user, "dashboard.exported", "dashboard", d.id, {"format": "pdf"}, request)
    db.commit()
    fname = d.name.replace(" ", "_")
    return StreamingResponse(io.BytesIO(data), media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{fname}.pdf"'})


@router.get("/departments")
def departments():
    return DEPARTMENTS
