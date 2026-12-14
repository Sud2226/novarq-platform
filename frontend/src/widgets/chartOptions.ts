import type { EChartsOption } from "echarts";
import { fmtNumber } from "../lib/format";
import type { QueryResult, WidgetConfig, WidgetType } from "../lib/types";
import { PALETTES, SEQUENTIAL } from "./registry";

const TEXT = "#334155";
const MUTED = "#64748b";
const GRID = "#e2e8f0";

type Kind = "number" | "currency" | "percent";

function kindOf(res: QueryResult, measureName: string, cfg: WidgetConfig): Kind {
  if (cfg.format) return cfg.format;
  const c = res.columns.find((x) => x.name === measureName);
  return c?.semantic_type === "currency" ? "currency" : "number";
}

const axisLabel = { color: MUTED, fontSize: 11, hideOverlap: true };
const tooltipBase = {
  backgroundColor: "#0b1b3f",
  borderWidth: 0,
  textStyle: { color: "#fff", fontSize: 12 },
  extraCssText: "border-radius:8px;box-shadow:0 8px 24px rgba(2,6,23,.25);",
};

/** Pivot rows with two dimensions into series keyed by the 2nd dimension. Colour follows the series name (stable), not its rank. */
function pivot(res: QueryResult, d0: string, d1: string, m: string) {
  const cats: string[] = [];
  const seriesNames: string[] = [];
  const map = new Map<string, Map<string, number>>();
  for (const r of res.rows) {
    const c = String(r[d0] ?? "(blank)");
    const s = String(r[d1] ?? "(blank)");
    if (!cats.includes(c)) cats.push(c);
    if (!seriesNames.includes(s)) seriesNames.push(s);
    if (!map.has(s)) map.set(s, new Map());
    map.get(s)!.set(c, Number(r[m] ?? 0));
  }
  const sorted = [...seriesNames].sort(); // stable colour assignment per entity
  return { cats, series: sorted.map((s) => ({ name: s, data: cats.map((c) => map.get(s)?.get(c) ?? 0) })) };
}

export function buildOption(type: WidgetType, res: QueryResult, cfg: WidgetConfig): EChartsOption {
  const palette = cfg.color ? [cfg.color, ...(PALETTES[cfg.palette || "Corporate"] || PALETTES.Corporate).slice(1)] : PALETTES[cfg.palette || "Corporate"] || PALETTES.Corporate;
  const dims = res.columns.filter((c) => c.role === "dimension").map((c) => c.name);
  const meas = res.columns.filter((c) => c.role === "measure").map((c) => c.name);
  const showLabels = !!cfg.show_labels;
  const legendOn = cfg.show_legend !== false;
  const k0 = kindOf(res, meas[0], cfg);
  const fmt = (v: unknown, k: Kind = k0) => fmtNumber(v, k);
  const base: EChartsOption = {
    color: palette,
    textStyle: { fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif", color: TEXT },
    animationDuration: 400,
  };

  if (type === "pie" || type === "donut" || type === "funnel") {
    let rows = res.rows.map((r) => ({ name: String(r[dims[0]] ?? "(blank)"), value: Number(r[meas[0]] ?? 0) }));
    if (type !== "funnel" && rows.length > 8) {
      // never generate a 9th hue: fold the tail into "Other"
      const head = rows.slice(0, 7);
      const other = rows.slice(7).reduce((a, b) => a + b.value, 0);
      rows = [...head, { name: "Other", value: other }];
    }
    const total = rows.reduce((a, b) => a + b.value, 0);
    if (type === "funnel") {
      return {
        ...base,
        tooltip: { ...tooltipBase, trigger: "item", valueFormatter: (v) => fmt(v) },
        series: [{ type: "funnel", left: "8%", right: "8%", top: 8, bottom: 8, gap: 2, sort: "descending", data: rows,
          label: { show: true, position: "inside", color: "#fff", fontSize: 11, formatter: (p: { name: string; value: number }) => `${p.name}\n${fmt(p.value)}` },
          itemStyle: { borderColor: "#fff", borderWidth: 2 } }],
      } as EChartsOption;
    }
    return {
      ...base,
      tooltip: { ...tooltipBase, trigger: "item", formatter: (p: unknown) => { const x = p as { name: string; value: number; percent: number; marker: string }; return `${x.marker}${x.name}<br/><b>${fmt(x.value)}</b> · ${x.percent}%`; } },
      legend: legendOn ? { type: "scroll", orient: "vertical", right: 0, top: "middle", textStyle: { color: TEXT, fontSize: 11 }, icon: "circle", itemWidth: 8, itemHeight: 8 } : undefined,
      graphic: type === "donut" ? [{ type: "text", left: legendOn ? "31%" : "center", top: "middle", style: { text: `${fmt(total)}\nTotal`, align: "center", fill: "#0b1b3f", fontSize: 14, fontWeight: 600, lineHeight: 18 } } as never] : undefined,
      series: [{
        type: "pie", radius: type === "donut" ? ["52%", "78%"] : ["0%", "78%"], center: [legendOn ? "35%" : "50%", "50%"], data: rows,
        itemStyle: { borderColor: "#fff", borderWidth: 2, borderRadius: type === "donut" ? 4 : 0 },
        label: { show: showLabels, formatter: "{d}%", fontSize: 11, color: TEXT }, labelLine: { show: showLabels },
        emphasis: { scale: true, scaleSize: 4 },
      }],
    } as EChartsOption;
  }

  if (type === "gauge") {
    const v = Number(res.rows[0]?.[meas[0]] ?? 0);
    const max = cfg.target && cfg.target > 0 ? cfg.target : Math.max(1, Math.pow(10, Math.ceil(Math.log10(Math.abs(v) || 1))));
    return {
      ...base,
      series: [{
        type: "gauge", startAngle: 210, endAngle: -30, min: 0, max, radius: "92%", center: ["50%", "58%"],
        progress: { show: true, width: 14, roundCap: true, itemStyle: { color: palette[0] } },
        axisLine: { lineStyle: { width: 14, color: [[1, "#e2e8f0"]] }, roundCap: true },
        pointer: { show: false }, axisTick: { show: false }, splitLine: { show: false },
        axisLabel: { show: false },
        title: { show: true, offsetCenter: [0, "38%"], color: MUTED, fontSize: 11 },
        detail: { valueAnimation: true, offsetCenter: [0, "0%"], fontSize: 22, fontWeight: 600, color: "#0b1b3f", formatter: (x: number) => fmt(x) },
        data: [{ value: v, name: cfg.target ? `${Math.round((v / max) * 100)}% of ${fmt(max)} target` : "" }],
      }],
    } as EChartsOption;
  }

  if (type === "heatmap") {
    const xs: string[] = [], ys: string[] = [];
    const data: [number, number, number][] = [];
    for (const r of res.rows) {
      const x = String(r[dims[0]] ?? "(blank)"), y = String(r[dims[1]] ?? "(blank)");
      if (!xs.includes(x)) xs.push(x);
      if (!ys.includes(y)) ys.push(y);
    }
    xs.sort(); ys.sort();
    let max = 0;
    for (const r of res.rows) {
      const v = Number(r[meas[0]] ?? 0);
      max = Math.max(max, v);
      data.push([xs.indexOf(String(r[dims[0]] ?? "(blank)")), ys.indexOf(String(r[dims[1]] ?? "(blank)")), v]);
    }
    return {
      ...base,
      tooltip: { ...tooltipBase, formatter: (p: unknown) => { const d = (p as { data: [number, number, number] }).data; return `${xs[d[0]]} · ${ys[d[1]]}<br/><b>${fmt(d[2])}</b>`; } },
      grid: { left: 8, right: 8, top: 8, bottom: 44, containLabel: true },
      xAxis: { type: "category", data: xs, axisLabel, axisLine: { show: false }, axisTick: { show: false }, splitArea: { show: false } },
      yAxis: { type: "category", data: ys, axisLabel, axisLine: { show: false }, axisTick: { show: false } },
      visualMap: { min: 0, max: max || 1, calculable: false, orient: "horizontal", left: "center", bottom: 0, itemHeight: 120, itemWidth: 10, inRange: { color: SEQUENTIAL }, textStyle: { color: MUTED, fontSize: 10 }, formatter: (v: unknown) => fmt(v) },
      series: [{ type: "heatmap", data, itemStyle: { borderColor: "#fff", borderWidth: 2, borderRadius: 3 }, label: { show: showLabels, fontSize: 10, formatter: (p: unknown) => fmt((p as { data: number[] }).data[2]) } }],
    } as EChartsOption;
  }

  if (type === "scatter") {
    const [mx, my] = meas;
    return {
      ...base,
      tooltip: { ...tooltipBase, trigger: "item", formatter: (p: unknown) => { const d = (p as { data: [number, number, string] }).data; return `<b>${d[2]}</b><br/>${mx}: ${fmt(d[0], kindOf(res, mx, {}))}<br/>${my}: ${fmt(d[1], kindOf(res, my, {}))}`; } },
      grid: { left: 8, right: 16, top: 16, bottom: 28, containLabel: true },
      xAxis: { type: "value", name: mx, nameLocation: "middle", nameGap: 26, nameTextStyle: { color: MUTED, fontSize: 11 }, axisLabel: { ...axisLabel, formatter: (v: number) => fmtNumber(v) }, splitLine: { lineStyle: { color: GRID } } },
      yAxis: { type: "value", name: my, nameTextStyle: { color: MUTED, fontSize: 11 }, axisLabel: { ...axisLabel, formatter: (v: number) => fmtNumber(v) }, splitLine: { lineStyle: { color: GRID } } },
      series: [{ type: "scatter", symbolSize: 10, data: res.rows.map((r) => [Number(r[mx] ?? 0), Number(r[my] ?? 0), String(r[dims[0]] ?? "")]), itemStyle: { borderColor: "#fff", borderWidth: 2, opacity: 0.85 } }],
    } as EChartsOption;
  }

  if (type === "waterfall") {
    const cats = res.rows.map((r) => String(r[dims[0]] ?? "(blank)"));
    const vals = res.rows.map((r) => Number(r[meas[0]] ?? 0));
    const helper: number[] = [], up: (number | string)[] = [], down: (number | string)[] = [];
    let run = 0;
    vals.forEach((v) => {
      if (v >= 0) { helper.push(run); up.push(v); down.push("-"); run += v; }
      else { run += v; helper.push(run); up.push("-"); down.push(-v); }
    });
    return {
      ...base,
      tooltip: { ...tooltipBase, trigger: "axis", axisPointer: { type: "shadow" }, formatter: (ps: unknown) => { const arr = ps as { dataIndex: number }[]; const i = arr[0].dataIndex; return `${cats[i]}<br/><b>${fmt(vals[i])}</b>`; } },
      grid: { left: 8, right: 16, top: 16, bottom: 8, containLabel: true },
      xAxis: { type: "category", data: [...cats, "Total"], axisLabel, axisTick: { show: false }, axisLine: { lineStyle: { color: GRID } } },
      yAxis: { type: "value", axisLabel: { ...axisLabel, formatter: (v: number) => fmtNumber(v) }, splitLine: { lineStyle: { color: GRID } } },
      series: [
        { type: "bar", stack: "w", data: [...helper, 0], itemStyle: { color: "transparent" }, emphasis: { disabled: true }, silent: true },
        { type: "bar", stack: "w", name: "Increase", data: [...up, "-"], itemStyle: { color: palette[0], borderRadius: 3 }, barMaxWidth: 36 },
        { type: "bar", stack: "w", name: "Decrease", data: [...down, "-"], itemStyle: { color: "#ec4647", borderRadius: 3 }, barMaxWidth: 36 },
        { type: "bar", stack: "w", name: "Total", data: [...cats.map(() => "-"), run], itemStyle: { color: "#0b1b3f", borderRadius: 3 }, barMaxWidth: 36,
          label: { show: true, position: "top", color: TEXT, fontSize: 11, formatter: (p: unknown) => fmt((p as { value: number }).value) } },
      ],
    } as EChartsOption;
  }

  // ---- cartesian: bar / hbar / line / area / stacked
  const stacked = type === "stacked_bar" || type === "stacked_area";
  const isLine = type === "line" || type === "area" || type === "stacked_area";
  const horizontal = type === "hbar";
  let cats: string[];
  let series: { name: string; data: number[] }[];
  if (dims.length >= 2) {
    const p = pivot(res, dims[0], dims[1], meas[0]);
    cats = p.cats;
    series = p.series;
  } else {
    cats = res.rows.map((r) => String(r[dims[0]] ?? "(blank)"));
    series = meas.map((m) => ({ name: m, data: res.rows.map((r) => Number(r[m] ?? 0)) }));
  }
  if (horizontal) {
    cats = [...cats].reverse();
    series = series.map((s) => ({ ...s, data: [...s.data].reverse() }));
  }
  const multi = series.length > 1;
  const catAxis = { type: "category" as const, data: cats, axisLabel: { ...axisLabel, width: horizontal ? 120 : 90, overflow: "truncate" as const }, axisTick: { show: false }, axisLine: { lineStyle: { color: GRID } }, boundaryGap: !isLine };
  const valAxis = { type: "value" as const, axisLabel: { ...axisLabel, formatter: (v: number) => fmtNumber(v) }, splitLine: { lineStyle: { color: GRID } } };
  return {
    ...base,
    tooltip: { ...tooltipBase, trigger: "axis", axisPointer: { type: isLine ? "line" : "shadow", lineStyle: { color: "#94a3b8" } }, valueFormatter: (v) => fmt(v) },
    legend: multi && legendOn ? { type: "scroll", top: 0, left: 0, textStyle: { color: TEXT, fontSize: 11 }, icon: "roundRect", itemWidth: 10, itemHeight: 10 } : undefined,
    grid: { left: 8, right: 16, top: multi && legendOn ? 32 : 12, bottom: 8, containLabel: true },
    xAxis: horizontal ? valAxis : catAxis,
    yAxis: horizontal ? catAxis : valAxis,
    dataZoom: !horizontal && cats.length > 40 ? [{ type: "inside" }] : undefined,
    series: series.map((s, i) =>
      isLine
        ? {
            name: s.name, type: "line", data: s.data, smooth: cfg.smooth !== false, showSymbol: cats.length <= 24, symbolSize: 8, lineStyle: { width: 2 },
            stack: stacked ? "s" : undefined,
            areaStyle: type === "line" ? undefined : { opacity: stacked ? 0.85 : 0.15 },
            label: { show: showLabels && !multi, position: "top", fontSize: 10, color: TEXT, formatter: (p: unknown) => fmt((p as { value: number }).value) },
            emphasis: { focus: "series" },
          }
        : {
            name: s.name, type: "bar", data: s.data, stack: stacked ? "s" : undefined, barMaxWidth: 36, barGap: "10%",
            itemStyle: { borderRadius: stacked ? 0 : horizontal ? [0, 4, 4, 0] : [4, 4, 0, 0], borderColor: stacked ? "#fff" : undefined, borderWidth: stacked ? 1 : 0, color: !multi && cfg.color ? cfg.color : undefined },
            label: { show: showLabels && (!stacked || i === series.length - 1), position: horizontal ? "right" : "top", fontSize: 10, color: TEXT, formatter: (p: unknown) => fmt((p as { value: number }).value) },
            emphasis: { focus: "series" },
          },
    ),
  } as EChartsOption;
}
