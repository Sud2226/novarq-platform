export type DateRange = { start: string | null; end: string | null };

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const addDays = (d: Date, n: number) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);

export const DATE_PRESETS: { key: string; label: string }[] = [
  { key: "all", label: "All time" },
  { key: "last_7", label: "Last 7 days" },
  { key: "last_30", label: "Last 30 days" },
  { key: "last_90", label: "Last 90 days" },
  { key: "this_month", label: "This month" },
  { key: "last_month", label: "Last month" },
  { key: "this_quarter", label: "This quarter" },
  { key: "this_fy", label: "This financial year" },
  { key: "last_fy", label: "Last financial year" },
  { key: "fy_to_date", label: "FY to date" },
  { key: "this_year", label: "This calendar year" },
  { key: "custom", label: "Custom range" },
];

export function fyStart(date: Date, fyMonth: number): Date {
  const m = fyMonth - 1;
  const y = date.getMonth() >= m ? date.getFullYear() : date.getFullYear() - 1;
  return new Date(y, m, 1);
}

export function fyLabel(start: Date, fyMonth: number) {
  if (fyMonth === 1) return `FY${start.getFullYear()}`;
  return `FY${start.getFullYear()}-${String(start.getFullYear() + 1).slice(2)}`;
}

/** Resolve a preset into a concrete range. `anchor` lets "this FY" follow the data (latest date) rather than today. */
export function resolvePreset(key: string, fyMonth: number, anchor: Date = new Date(), custom?: DateRange): DateRange {
  const t = new Date(anchor.getFullYear(), anchor.getMonth(), anchor.getDate());
  switch (key) {
    case "last_7": return { start: iso(addDays(t, -6)), end: iso(t) };
    case "last_30": return { start: iso(addDays(t, -29)), end: iso(t) };
    case "last_90": return { start: iso(addDays(t, -89)), end: iso(t) };
    case "this_month": return { start: iso(new Date(t.getFullYear(), t.getMonth(), 1)), end: iso(new Date(t.getFullYear(), t.getMonth() + 1, 0)) };
    case "last_month": return { start: iso(new Date(t.getFullYear(), t.getMonth() - 1, 1)), end: iso(new Date(t.getFullYear(), t.getMonth(), 0)) };
    case "this_quarter": {
      const q = Math.floor(t.getMonth() / 3) * 3;
      return { start: iso(new Date(t.getFullYear(), q, 1)), end: iso(new Date(t.getFullYear(), q + 3, 0)) };
    }
    case "this_fy": {
      const s = fyStart(t, fyMonth);
      return { start: iso(s), end: iso(new Date(s.getFullYear() + 1, s.getMonth(), 0)) };
    }
    case "last_fy": {
      const s = fyStart(t, fyMonth);
      return { start: iso(new Date(s.getFullYear() - 1, s.getMonth(), 1)), end: iso(addDays(s, -1)) };
    }
    case "fy_to_date": return { start: iso(fyStart(t, fyMonth)), end: iso(t) };
    case "this_year": return { start: `${t.getFullYear()}-01-01`, end: `${t.getFullYear()}-12-31` };
    case "custom": return custom || { start: null, end: null };
    default: return { start: null, end: null };
  }
}

/** Turn a time-grain label from a chart (e.g. 2024-05, 2024-Q2, FY2024-25) into a date range for drill-down. */
export function labelToRange(label: string, grain: string, fyMonth: number): DateRange | null {
  let m: RegExpMatchArray | null;
  if (grain === "day" && (m = label.match(/^(\d{4})-(\d{2})-(\d{2})$/))) return { start: label, end: label };
  if (grain === "week" && /^\d{4}-\d{2}-\d{2}$/.test(label)) {
    const d = new Date(label);
    return { start: label, end: iso(addDays(d, 6)) };
  }
  if (grain === "month" && (m = label.match(/^(\d{4})-(\d{2})$/))) {
    const y = +m[1], mo = +m[2] - 1;
    return { start: iso(new Date(y, mo, 1)), end: iso(new Date(y, mo + 1, 0)) };
  }
  if (grain === "quarter" && (m = label.match(/^(\d{4})-Q(\d)$/))) {
    const y = +m[1], q = (+m[2] - 1) * 3;
    return { start: iso(new Date(y, q, 1)), end: iso(new Date(y, q + 3, 0)) };
  }
  if (grain === "year" && (m = label.match(/^(\d{4})$/))) return { start: `${m[1]}-01-01`, end: `${m[1]}-12-31` };
  if (grain === "fiscal_year" && (m = label.match(/^FY(\d{4})/))) {
    const s = new Date(+m[1], fyMonth - 1, 1);
    return { start: iso(s), end: iso(new Date(s.getFullYear() + 1, s.getMonth(), 0)) };
  }
  if (grain === "fiscal_quarter" && (m = label.match(/^FY(\d{4})\S* Q(\d)$/))) {
    const s = new Date(+m[1], fyMonth - 1 + (+m[2] - 1) * 3, 1);
    return { start: iso(s), end: iso(new Date(s.getFullYear(), s.getMonth() + 3, 0)) };
  }
  return null;
}

export const GRAINS = [
  { key: "", label: "Exact value" },
  { key: "hour", label: "Hour" },
  { key: "day", label: "Day" },
  { key: "week", label: "Week" },
  { key: "month", label: "Month" },
  { key: "quarter", label: "Quarter" },
  { key: "year", label: "Year" },
  { key: "fiscal_quarter", label: "Financial quarter" },
  { key: "fiscal_year", label: "Financial year" },
];
