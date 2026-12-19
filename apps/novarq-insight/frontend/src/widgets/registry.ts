import {
  AlignLeft,
  AreaChart,
  BarChart3,
  BarChartHorizontal,
  CircleDot,
  Filter,
  Gauge,
  Grid3x3,
  Hash,
  Image,
  Layers,
  LineChart,
  PieChart,
  Table,
  TableProperties,
  TrendingUp,
  Donut,
  ChartColumnStacked,
  type LucideIcon,
} from "lucide-react";
import type { WidgetType } from "../lib/types";

export type WidgetDef = {
  type: WidgetType;
  label: string;
  icon: LucideIcon;
  group: "Metrics" | "Charts" | "Tables" | "Content";
  w: number;
  h: number;
  dims: [number, number]; // min, max
  measures: [number, number];
  hint: string;
};

export const WIDGETS: WidgetDef[] = [
  { type: "kpi", label: "KPI card", icon: Hash, group: "Metrics", w: 3, h: 2, dims: [0, 0], measures: [1, 1], hint: "A headline number with change vs the previous period" },
  { type: "gauge", label: "Gauge", icon: Gauge, group: "Metrics", w: 3, h: 3, dims: [0, 0], measures: [1, 1], hint: "Progress of a measure toward a target" },
  { type: "progress", label: "Progress", icon: TrendingUp, group: "Metrics", w: 3, h: 2, dims: [0, 0], measures: [1, 1], hint: "Bar showing progress toward a target" },
  { type: "bar", label: "Column chart", icon: BarChart3, group: "Charts", w: 6, h: 4, dims: [1, 2], measures: [1, 3], hint: "Compare values across categories" },
  { type: "hbar", label: "Bar chart", icon: BarChartHorizontal, group: "Charts", w: 6, h: 4, dims: [1, 2], measures: [1, 3], hint: "Ranked categories with long names" },
  { type: "stacked_bar", label: "Stacked column", icon: ChartColumnStacked, group: "Charts", w: 6, h: 4, dims: [2, 2], measures: [1, 1], hint: "Composition across a second dimension" },
  { type: "line", label: "Line chart", icon: LineChart, group: "Charts", w: 6, h: 4, dims: [1, 2], measures: [1, 3], hint: "Trends over time" },
  { type: "area", label: "Area chart", icon: AreaChart, group: "Charts", w: 6, h: 4, dims: [1, 2], measures: [1, 3], hint: "Volume over time" },
  { type: "stacked_area", label: "Stacked area", icon: Layers, group: "Charts", w: 6, h: 4, dims: [2, 2], measures: [1, 1], hint: "Composition over time" },
  { type: "pie", label: "Pie chart", icon: PieChart, group: "Charts", w: 4, h: 4, dims: [1, 1], measures: [1, 1], hint: "Share of a whole (few categories)" },
  { type: "donut", label: "Donut chart", icon: Donut, group: "Charts", w: 4, h: 4, dims: [1, 1], measures: [1, 1], hint: "Share of a whole with a total" },
  { type: "waterfall", label: "Waterfall", icon: BarChart3, group: "Charts", w: 6, h: 4, dims: [1, 1], measures: [1, 1], hint: "How values build up to a total" },
  { type: "funnel", label: "Funnel", icon: Filter, group: "Charts", w: 4, h: 4, dims: [1, 1], measures: [1, 1], hint: "Stages that narrow down" },
  { type: "scatter", label: "Scatter plot", icon: CircleDot, group: "Charts", w: 6, h: 4, dims: [1, 1], measures: [2, 2], hint: "Relationship between two measures" },
  { type: "heatmap", label: "Heatmap", icon: Grid3x3, group: "Charts", w: 6, h: 4, dims: [2, 2], measures: [1, 1], hint: "Intensity across two dimensions" },
  { type: "table", label: "Data grid", icon: Table, group: "Tables", w: 12, h: 5, dims: [0, 4], measures: [0, 4], hint: "Raw records or a grouped table" },
  { type: "pivot", label: "Pivot table", icon: TableProperties, group: "Tables", w: 6, h: 5, dims: [2, 2], measures: [1, 1], hint: "Rows × columns cross-tab" },
  { type: "text", label: "Text block", icon: AlignLeft, group: "Content", w: 4, h: 2, dims: [0, 0], measures: [0, 0], hint: "Headings, notes and commentary" },
  { type: "image", label: "Image", icon: Image, group: "Content", w: 3, h: 3, dims: [0, 0], measures: [0, 0], hint: "Logo or picture from a URL" },
];

export const WIDGET_MAP = Object.fromEntries(WIDGETS.map((w) => [w.type, w])) as Record<WidgetType, WidgetDef>;

export const AGGS = [
  { key: "sum", label: "Sum" },
  { key: "avg", label: "Average" },
  { key: "count", label: "Count" },
  { key: "count_distinct", label: "Distinct count" },
  { key: "min", label: "Minimum" },
  { key: "max", label: "Maximum" },
  { key: "median", label: "Median" },
];

/** Categorical palettes; hues are assigned in fixed order (never cycled by rank). */
export const PALETTES: Record<string, string[]> = {
  Corporate: ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"],
  Ocean: ["#1d4ed8", "#0891b2", "#0d9488", "#4f46e5", "#0284c7", "#059669", "#7c3aed", "#64748b"],
  Navy: ["#0b1b3f", "#2563eb", "#60a5fa", "#94a3b8", "#1e40af", "#3b82f6", "#bfdbfe", "#475569"],
  Warm: ["#ea580c", "#d97706", "#dc2626", "#db2777", "#9333ea", "#ca8a04", "#b91c1c", "#78716c"],
};
export const SEQUENTIAL = ["#eff5ff", "#bfd7fb", "#7fb0f2", "#3b82f6", "#1d4ed8", "#0b1b3f"];
