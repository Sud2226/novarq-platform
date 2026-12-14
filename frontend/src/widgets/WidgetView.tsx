import { useQuery } from "@tanstack/react-query";
import ReactECharts from "echarts-for-react";
import { ArrowDownRight, ArrowUpRight, ImageOff, Minus } from "lucide-react";
import { useMemo } from "react";
import { cn } from "../components/ui";
import { api } from "../lib/api";
import { fmtCell, fmtNumber } from "../lib/format";
import type { QueryResult, Runtime, Widget } from "../lib/types";
import { buildOption } from "./chartOptions";
import { WIDGET_MAP } from "./registry";

export type DrillEvent = { column: string; value: unknown; grain?: string | null };

export function useWidgetData(widget: Pick<Widget, "widget_type" | "config">, runtime: Runtime, enabled = true) {
  return useQuery({
    queryKey: ["widget-data", widget.widget_type, widget.config, runtime],
    queryFn: () => api<QueryResult>("/api/widget-data", { body: { widget_type: widget.widget_type, config: widget.config, runtime } }),
    enabled: enabled && !["text", "image"].includes(widget.widget_type) && !!widget.config.dataset_id,
    staleTime: 30_000,
    retry: false,
  });
}

function Shimmer() {
  return (
    <div className="flex h-full flex-col justify-end gap-2 p-1">
      <div className="h-3 w-1/3 animate-pulse rounded bg-slate-100" />
      <div className="flex flex-1 items-end gap-2">
        {[40, 70, 55, 85, 60, 75].map((h, i) => (
          <div key={i} className="flex-1 animate-pulse rounded-t bg-slate-100" style={{ height: `${h}%` }} />
        ))}
      </div>
    </div>
  );
}

function Notice({ children, tone = "muted" }: { children: React.ReactNode; tone?: "muted" | "error" }) {
  return <div className={cn("flex h-full items-center justify-center px-3 text-center text-xs", tone === "error" ? "text-red-600" : "text-slate-400")}>{children}</div>;
}

export function WidgetView({ widget, runtime, onDrill }: { widget: Widget; runtime: Runtime; onDrill?: (e: DrillEvent) => void }) {
  const t = widget.widget_type;
  const cfg = widget.config;
  const q = useWidgetData(widget, runtime);

  if (t === "text") {
    return <div className="prose-sm h-full overflow-auto whitespace-pre-wrap text-sm leading-relaxed text-slate-700">{cfg.content || <span className="text-slate-400">Double-click to edit text in the side panel.</span>}</div>;
  }
  if (t === "image") {
    return cfg.url ? (
      <img src={cfg.url} alt={widget.title} className="h-full w-full rounded-md" style={{ objectFit: (cfg.fit as "contain" | "cover") || "contain" }} />
    ) : (
      <Notice>
        <ImageOff className="mr-1 size-4" /> Add an image URL in the side panel
      </Notice>
    );
  }
  if (!cfg.dataset_id) return <Notice>Choose a dataset in the side panel to connect this {WIDGET_MAP[t]?.label.toLowerCase()}.</Notice>;
  if (q.isLoading) return <Shimmer />;
  if (q.error) return <Notice tone="error">{(q.error as Error).message}</Notice>;
  const res = q.data!;
  if (!res.rows.length) return <Notice>No data for the current filters.</Notice>;

  if (t === "kpi") return <Kpi res={res} widget={widget} />;
  if (t === "progress") return <Progress res={res} widget={widget} />;
  if (t === "table") return <DataTable res={res} onDrill={onDrill} />;
  if (t === "pivot") return <Pivot res={res} widget={widget} />;
  return <Chart res={res} widget={widget} onDrill={onDrill} />;
}

function Chart({ res, widget, onDrill }: { res: QueryResult; widget: Widget; onDrill?: (e: DrillEvent) => void }) {
  const option = useMemo(() => buildOption(widget.widget_type, res, widget.config), [res, widget.widget_type, widget.config]);
  const dimCols = res.columns.filter((c) => c.role === "dimension");
  const events = useMemo(
    () => ({
      click: (p: { name?: string; seriesName?: string; data?: unknown }) => {
        if (!onDrill || !dimCols.length) return;
        const t = widget.widget_type;
        let label = p.name;
        if (t === "scatter") label = (p.data as unknown[])?.[2] as string;
        if (t === "heatmap") {
          const d = p.data as [number, number, number];
          const xs = [...new Set(res.rows.map((r) => String(r[dimCols[0].name] ?? "(blank)")))].sort();
          label = xs[d[0]];
        }
        if (label === undefined || label === "Other" || label === "Total") return;
        const d0 = dimCols[0];
        const raw = res.rows.find((r) => String(r[d0.name] ?? "(blank)") === label)?.[d0.name];
        onDrill({ column: d0.source || d0.name, value: raw === undefined ? label : raw, grain: d0.grain });
      },
    }),
    [onDrill, dimCols, res.rows, widget.widget_type],
  );
  return <ReactECharts option={option} notMerge lazyUpdate style={{ height: "100%", width: "100%" }} onEvents={events} opts={{ renderer: "svg" }} />;
}

function Kpi({ res, widget }: { res: QueryResult; widget: Widget }) {
  const col = res.columns[0];
  const v = res.rows[0]?.[col.name] as number | null;
  const kind = widget.config.format || (col.semantic_type === "currency" ? "currency" : "number");
  const prev = res.previous?.[0]?.[col.name] as number | null | undefined;
  const delta = prev ? ((v ?? 0) - prev) / Math.abs(prev) : null;
  const target = widget.config.target;
  return (
    <div className="flex h-full flex-col justify-center">
      <div className="text-[clamp(1.4rem,3.2vw,2.1rem)] font-semibold leading-none tracking-tight text-navy-900" title={fmtNumber(v, kind, true)}>
        {fmtNumber(v, kind)}
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs">
        {delta !== null ? (
          <span className={cn("inline-flex items-center gap-0.5 rounded px-1.5 py-0.5 font-medium", delta > 0 ? "bg-emerald-50 text-emerald-700" : delta < 0 ? "bg-red-50 text-red-700" : "bg-slate-100 text-slate-600")}>
            {delta > 0 ? <ArrowUpRight className="size-3" /> : delta < 0 ? <ArrowDownRight className="size-3" /> : <Minus className="size-3" />}
            {(delta * 100).toFixed(1)}%
          </span>
        ) : null}
        {delta !== null && <span className="text-slate-400">vs {widget.config.compare === "previous_year" ? "same period last year" : "previous period"} ({fmtNumber(prev, kind)})</span>}
        {delta === null && widget.config.compare && <span className="text-slate-400">Pick a date range to compare</span>}
        {target ? <span className="text-slate-500">Target {fmtNumber(target, kind)}</span> : null}
      </div>
    </div>
  );
}

function Progress({ res, widget }: { res: QueryResult; widget: Widget }) {
  const col = res.columns[0];
  const v = Number(res.rows[0]?.[col.name] ?? 0);
  const kind = widget.config.format || (col.semantic_type === "currency" ? "currency" : "number");
  const target = widget.config.target || 0;
  const pct = target ? Math.min(1, v / target) : 0;
  return (
    <div className="flex h-full flex-col justify-center gap-2">
      <div className="flex items-baseline justify-between">
        <span className="text-2xl font-semibold text-navy-900">{fmtNumber(v, kind)}</span>
        <span className="text-xs text-slate-500">{target ? `${(pct * 100).toFixed(0)}% of ${fmtNumber(target, kind)}` : "Set a target"}</span>
      </div>
      <div className="h-2.5 overflow-hidden rounded-full bg-slate-100">
        <div className="h-full rounded-full transition-all" style={{ width: `${pct * 100}%`, background: widget.config.color || "#2563eb" }} />
      </div>
    </div>
  );
}

export function DataTable({ res, onDrill, compact }: { res: QueryResult; onDrill?: (e: DrillEvent) => void; compact?: boolean }) {
  return (
    <div className="h-full overflow-auto scrollbar-thin">
      <table className="w-full border-separate border-spacing-0 text-left text-xs">
        <thead className="sticky top-0 z-10 bg-slate-50">
          <tr>
            {res.columns.map((c) => (
              <th key={c.name} className={cn("whitespace-nowrap border-b border-slate-200 px-2.5 py-2 font-semibold text-slate-600", c.data_type === "number" || c.role === "measure" ? "text-right" : "")}>
                {c.name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {res.rows.map((r, i) => (
            <tr key={i} className="hover:bg-brand-50/50">
              {res.columns.map((c) => {
                const num = typeof r[c.name] === "number";
                const clickable = onDrill && c.role !== "measure" && !num && r[c.name] !== null;
                return (
                  <td
                    key={c.name}
                    onClick={clickable ? () => onDrill!({ column: c.source || c.name, value: r[c.name], grain: c.grain }) : undefined}
                    className={cn("whitespace-nowrap border-b border-slate-100 px-2.5", compact ? "py-1" : "py-1.5", num ? "text-right tabular-nums" : "", clickable && "cursor-pointer hover:text-brand-700")}
                  >
                    {c.role === "measure" ? fmtNumber(r[c.name], c.semantic_type === "currency" ? "currency" : "number", true) : fmtCell(r[c.name], c.data_type)}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      {res.total_rows !== undefined && res.total_rows > res.rows.length && (
        <div className="px-2.5 py-2 text-[11px] text-slate-400">
          Showing {res.rows.length.toLocaleString()} of {res.total_rows.toLocaleString()} rows
        </div>
      )}
    </div>
  );
}

function Pivot({ res, widget }: { res: QueryResult; widget: Widget }) {
  const dims = res.columns.filter((c) => c.role === "dimension");
  const m = res.columns.find((c) => c.role === "measure")!;
  const kind = widget.config.format || (m.semantic_type === "currency" ? "currency" : "number");
  const rowsK = [...new Set(res.rows.map((r) => String(r[dims[0].name] ?? "(blank)")))].sort();
  const colsK = [...new Set(res.rows.map((r) => String(r[dims[1].name] ?? "(blank)")))].sort();
  const cell = new Map<string, number>();
  res.rows.forEach((r) => cell.set(`${r[dims[0].name] ?? "(blank)"}\u0000${r[dims[1].name] ?? "(blank)"}`, Number(r[m.name] ?? 0)));
  const rowTot = (rk: string) => colsK.reduce((a, ck) => a + (cell.get(`${rk}\u0000${ck}`) || 0), 0);
  const colTot = (ck: string) => rowsK.reduce((a, rk) => a + (cell.get(`${rk}\u0000${ck}`) || 0), 0);
  const grand = rowsK.reduce((a, rk) => a + rowTot(rk), 0);
  const max = Math.max(...[...cell.values()], 1);
  return (
    <div className="h-full overflow-auto scrollbar-thin">
      <table className="w-full border-separate border-spacing-0 text-xs">
        <thead className="sticky top-0 bg-slate-50">
          <tr>
            <th className="border-b border-slate-200 px-2 py-2 text-left font-semibold text-slate-600">
              {dims[0].name} \ {dims[1].name}
            </th>
            {colsK.map((c) => (
              <th key={c} className="whitespace-nowrap border-b border-slate-200 px-2 py-2 text-right font-semibold text-slate-600">
                {c}
              </th>
            ))}
            <th className="border-b border-slate-200 px-2 py-2 text-right font-semibold text-navy-900">Total</th>
          </tr>
        </thead>
        <tbody>
          {rowsK.map((rk) => (
            <tr key={rk}>
              <td className="whitespace-nowrap border-b border-slate-100 px-2 py-1.5 font-medium text-slate-700">{rk}</td>
              {colsK.map((ck) => {
                const v = cell.get(`${rk}\u0000${ck}`);
                return (
                  <td key={ck} className="border-b border-slate-100 px-2 py-1.5 text-right tabular-nums" style={{ background: v ? `rgba(37,99,235,${(0.04 + (v / max) * 0.22).toFixed(3)})` : undefined }}>
                    {v === undefined ? "–" : fmtNumber(v, kind)}
                  </td>
                );
              })}
              <td className="border-b border-slate-100 px-2 py-1.5 text-right font-semibold tabular-nums">{fmtNumber(rowTot(rk), kind)}</td>
            </tr>
          ))}
          <tr className="bg-slate-50 font-semibold">
            <td className="px-2 py-1.5">Total</td>
            {colsK.map((ck) => (
              <td key={ck} className="px-2 py-1.5 text-right tabular-nums">
                {fmtNumber(colTot(ck), kind)}
              </td>
            ))}
            <td className="px-2 py-1.5 text-right tabular-nums">{fmtNumber(grand, kind)}</td>
          </tr>
        </tbody>
      </table>
    </div>
  );
}
