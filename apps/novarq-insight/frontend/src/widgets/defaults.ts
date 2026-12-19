import type { Column, Dataset, Dimension, Measure, WidgetConfig, WidgetType } from "../lib/types";
import { WIDGET_MAP } from "./registry";

const ID_LIKE = /(^id$|_id$|\bid\b|code|sku|number|^no$)/i;
const rankMeasure = (c: Column) =>
  /revenue|sales|amount|total|turnover|income|profit|value|net/i.test(c.name) ? 0 : /price|rate|discount|percent|pct|%|ratio|margin/i.test(c.name) ? 9 : 3;

/** Pick sensible columns so a freshly added widget renders something meaningful immediately. */
export function smartConfig(type: WidgetType, d: Dataset, base: WidgetConfig = {}): WidgetConfig {
  const def = WIDGET_MAP[type];
  const nums = d.columns.filter((c) => (c.data_type === "number" || c.data_type === "integer") && c.semantic_type !== "identifier").sort((a, b) => rankMeasure(a) - rankMeasure(b));
  const date = d.columns.find((c) => c.data_type === "date");
  const cats = d.columns
    .filter((c) => c.semantic_type === "categorical" && !ID_LIKE.test(c.name))
    .sort((a, b) => {
      const da = a.distinct ?? 10, db = b.distinct ?? 10;
      const ga = da >= 2 && da <= 30 ? 0 : 1, gb = db >= 2 && db <= 30 ? 0 : 1;
      return ga - gb || da - db;
    });
  const anyCol = (cats[0] || d.columns[0]).name;
  const m: Measure = nums[0] ? { column: nums[0].name, agg: "sum" } : { agg: "count" };
  let dims: Dimension[] = [];
  if (["line", "area"].includes(type) && date) dims = [{ column: date.name, grain: "month" }];
  else if (["stacked_bar", "stacked_area"].includes(type)) dims = [date ? { column: date.name, grain: "quarter" } : { column: cats[1]?.name || anyCol }, { column: anyCol }];
  else if (["heatmap", "pivot"].includes(type)) dims = [{ column: anyCol }, { column: cats[1]?.name || (date ? date.name : anyCol), grain: !cats[1] && date ? "quarter" : null }];
  else if (def.dims[0] > 0) dims = [{ column: anyCol }];
  const measures: Measure[] =
    type === "scatter" ? [m, nums[1] ? { column: nums[1].name, agg: "sum" } : m] : def.measures[1] > 0 && type !== "table" ? [m] : [];
  return {
    ...base,
    dataset_id: d.id,
    date_column: date?.name,
    dimensions: def.dims[1] ? dims : [],
    measures,
    filters: [],
    sort: [],
    limit: ["pie", "donut", "funnel"].includes(type) ? 8 : type === "table" ? 200 : type === "hbar" || type === "bar" ? 15 : undefined,
    format: type === "kpi" && nums[0]?.semantic_type === "currency" ? "currency" : base.format,
  };
}
