"""Server-side PDF report rendering for dashboards (charts + tables via ReportLab)."""
from __future__ import annotations

import io
from datetime import datetime, timezone

from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.charts.linecharts import HorizontalLineChart
from reportlab.graphics.charts.piecharts import Pie
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

NAVY = colors.HexColor("#0B1B3F")
BLUE = colors.HexColor("#2563EB")
PALETTE = [colors.HexColor(h) for h in ("#2563EB", "#0EA5E9", "#14B8A6", "#F59E0B", "#8B5CF6", "#EC4899", "#64748B", "#22C55E")]
SYMBOL = {"INR": "Rs ", "USD": "$", "EUR": "€", "GBP": "£"}


_ORG_CURRENCY = {"code": "INR"}


def _fmt(v, currency: str | None = None) -> str:
    indian = (currency or _ORG_CURRENCY["code"]) == "INR"
    if v is None:
        return "–"
    if isinstance(v, (int, float)):
        a = abs(v)
        s = f"{v / 1e7:.2f} Cr" if a >= 1e7 and indian else f"{v / 1e5:.2f} L" if a >= 1e5 and indian else \
            f"{v / 1e9:.2f}B" if a >= 1e9 else f"{v / 1e6:.2f}M" if a >= 1e6 else f"{v:,.2f}".rstrip("0").rstrip(".")
        return f"{SYMBOL.get(currency, '')}{s}" if currency else s
    return str(v)


def _chart(widget_type: str, res: dict, width: float) -> Drawing | None:
    cols = res["columns"]
    rows = res["rows"]
    dims = [c["name"] for c in cols if c["role"] == "dimension"]
    meas = [c["name"] for c in cols if c["role"] == "measure"]
    if not dims or not meas or not rows:
        return None
    d0, m0 = dims[0], meas[0]
    h = 170
    dr = Drawing(width, h)
    if widget_type in ("pie", "donut"):
        data = [(str(r[d0]), float(r[m0] or 0)) for r in rows[:8] if (r[m0] or 0) > 0]
        if not data:
            return None
        p = Pie()
        p.x, p.y, p.width, p.height = 20, 15, 140, 140
        p.data = [v for _, v in data]
        p.labels = None
        for i in range(len(data)):
            p.slices[i].fillColor = PALETTE[i % len(PALETTE)]
            p.slices[i].strokeColor = colors.white
        if widget_type == "donut":
            p.innerRadiusFraction = 0.55
        dr.add(p)
        total = sum(v for _, v in data) or 1
        for i, (label, v) in enumerate(data):
            y = 145 - i * 16
            dr.add(String(180, y, "■", fillColor=PALETTE[i % len(PALETTE)], fontSize=10))
            dr.add(String(194, y, f"{label[:28]}  {v / total:.1%}", fontSize=8, fillColor=NAVY))
        return dr
    labels = [str(r[d0])[:14] for r in rows[:24]]
    if len(dims) > 1:  # series = second dimension, keep simple: aggregate on first dim
        agg: dict[str, float] = {}
        for r in rows:
            agg[str(r[d0])] = agg.get(str(r[d0]), 0) + float(r[m0] or 0)
        labels = list(agg)[:24]
        series = [[agg[k] for k in labels]]
    else:
        series = [[float(r[m] or 0) for r in rows[:24]] for m in meas[:3]]
    if widget_type in ("line", "area", "stacked_area"):
        c = HorizontalLineChart()
        for i in range(len(series)):
            c.lines[i].strokeColor = PALETTE[i]
            c.lines[i].strokeWidth = 2
    else:
        c = VerticalBarChart()
        for i in range(len(series)):
            c.bars[i].fillColor = PALETTE[i]
            c.bars[i].strokeColor = None
    c.x, c.y, c.width, c.height = 45, 35, width - 60, h - 50
    c.data = series
    c.categoryAxis.categoryNames = labels
    c.categoryAxis.labels.fontSize = 6
    c.categoryAxis.labels.angle = 30 if len(labels) > 6 else 0
    c.categoryAxis.labels.boxAnchor = "ne" if len(labels) > 6 else "n"
    c.valueAxis.labels.fontSize = 7
    c.valueAxis.labelTextFormat = lambda v: _fmt(v)
    mn = min(min(s) for s in series)
    c.valueAxis.valueMin = min(0, mn)
    dr.add(c)
    return dr


def render(dashboard, items, filters_text: str, org_name: str, currency: str) -> bytes:
    _ORG_CURRENCY["code"] = currency
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=14 * mm, rightMargin=14 * mm, topMargin=14 * mm, bottomMargin=14 * mm,
                            title=dashboard.name, author="NOVARQ INSIGHT")
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Title"], textColor=NAVY, alignment=0, fontSize=20, spaceAfter=2)
    meta = ParagraphStyle("meta", parent=ss["Normal"], textColor=colors.HexColor("#475569"), fontSize=8.5)
    h3 = ParagraphStyle("h3", parent=ss["Heading3"], textColor=NAVY, fontSize=11, spaceBefore=8, spaceAfter=4)
    body = ParagraphStyle("b", parent=ss["Normal"], fontSize=9)
    story = [
        Paragraph(dashboard.name, h1),
        Paragraph(f"{org_name} · {dashboard.department} dashboard · Generated {datetime.now(timezone.utc).strftime('%d %b %Y %H:%M UTC')}", meta),
        Paragraph(f"Filters: {filters_text}", meta),
        Spacer(1, 6 * mm),
    ]
    page_w = landscape(A4)[0] - 28 * mm

    kpis = [(w, r) for w, r, _ in items if w.widget_type in ("kpi", "gauge", "progress") and r and r["rows"]]
    if kpis:
        cells = []
        for w, r in kpis:
            val = next(iter(r["rows"][0].values()))
            cur = currency if (w.config or {}).get("format") == "currency" or r["columns"][0].get("semantic_type") == "currency" else None
            delta = ""
            if r.get("previous"):
                prev = next(iter(r["previous"][0].values()))
                if prev:
                    delta = f"<br/><font size=8 color='#64748B'>{(val or 0) / prev - 1:+.1%} vs previous</font>"
            cells.append(Paragraph(f"<font size=8 color='#64748B'>{w.title}</font><br/><font size=16 color='#0B1B3F'><b>{_fmt(val, cur)}</b></font>{delta}", body))
        per_row = 4
        grid = [cells[i:i + per_row] + [""] * (per_row - len(cells[i:i + per_row])) for i in range(0, len(cells), per_row)]
        t = Table(grid, colWidths=[page_w / per_row] * per_row)
        t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")), ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                               ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8), ("LEFTPADDING", (0, 0), (-1, -1), 8)]))
        story += [t, Spacer(1, 4 * mm)]

    for w, res, err in items:
        if w.widget_type in ("kpi", "gauge", "progress") and res and res["rows"]:
            continue
        block = [Paragraph(w.title or w.widget_type.title(), h3)]
        if w.widget_type == "text":
            block.append(Paragraph((w.config or {}).get("content", "").replace("\n", "<br/>"), body))
        elif w.widget_type == "image":
            continue
        elif err:
            block.append(Paragraph(f"<font color='#B91C1C'>Not available: {err}</font>", body))
        elif not res or not res["rows"]:
            block.append(Paragraph("No data for the selected filters.", body))
        else:
            chart = _chart(w.widget_type, res, page_w * 0.6) if w.widget_type not in ("table", "pivot") else None
            if chart:
                block.append(chart)
            names = [c["name"] for c in res["columns"]]
            shown = res["rows"][:12 if chart else 30]
            data = [names] + [[_fmt(r[n]) if isinstance(r[n], (int, float)) else str(r[n] if r[n] is not None else "–")[:40] for n in names] for r in shown]
            t = Table(data, repeatRows=1, hAlign="LEFT", colWidths=None)
            t.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 7.5), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F5F9")]),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#CBD5E1")), ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
            ]))
            block.append(t)
            if res["row_count"] > len(shown):
                block.append(Paragraph(f"<font size=7 color='#64748B'>Showing {len(shown)} of {res['row_count']} rows. Full data in the Excel export.</font>", body))
        story.append(KeepTogether(block))

    def footer(canvas, _doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor("#64748B"))
        canvas.drawString(14 * mm, 8 * mm, "NOVARQ INSIGHT · Connect Data. Discover Intelligence. Drive Decisions.")
        canvas.drawRightString(landscape(A4)[0] - 14 * mm, 8 * mm, f"Page {_doc.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
