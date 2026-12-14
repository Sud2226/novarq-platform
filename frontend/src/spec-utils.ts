import type { SheetInfo, SourceSpec, Spec, StepSpec } from "./types";

export const emptySpec = (): Spec => ({
  base: "", sources: [], steps: [], dedupe: null,
  output: { columns: null, sort: [], sort_descending: false, format: "xlsx", file_name_pattern: "NOVARQ_Master_{YYYYMMDD}_{HHMM}", include_exception_sheets: true, include_lineage: false },
});

export const newStep = (source: string, left_on: string[] = [], right_on: string[] = []): StepSpec => ({
  type: "join", source, left_on, right_on, how: "left", cardinality: "m:1", on_violation: "warn", match_mode: "exact",
  ignore_leading_zeros: false, add_source_column: true,
});

export function aliasFor(name: string, taken: string[]): string {
  let base = name.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "").slice(0, 20) || "src";
  if (/^\d/.test(base)) base = "s_" + base;
  let a = base, i = 2;
  while (taken.includes(a)) a = `${base}_${i++}`;
  return a;
}

/** Columns a source contributes after selection, rename and aggregation (mirrors the backend). */
export function sourceColumns(s: SourceSpec, sheet?: SheetInfo): string[] {
  if (!sheet) return [];
  let cols = s.columns ?? sheet.columns.map((c) => c.name);
  cols = cols.map((c) => s.rename?.[c] || c);
  if (s.aggregate) {
    cols = [...s.aggregate.group_by, ...s.aggregate.measures.map((m) => m.alias || `${m.fn}_${m.column}`), `${s.alias}_record_count`];
  }
  return cols;
}

/** Master columns available as left keys before step `upto` (exclusive). */
export function masterColumns(spec: Spec, sheets: Map<string, SheetInfo>, upto: number): string[] {
  const base = spec.sources.find((s) => s.alias === spec.base);
  if (!base) return [];
  let cols = sourceColumns(base, sheets.get(base.sheet_id));
  spec.steps.slice(0, upto).forEach((st) => {
    const src = spec.sources.find((s) => s.alias === st.source);
    if (!src) return;
    const rc = sourceColumns(src, sheets.get(src.sheet_id));
    if (st.type === "append") {
      cols = [...cols, ...rc.filter((c) => !cols.includes(c))];
      if (st.add_source_column && !cols.includes("Source_Name")) cols.push("Source_Name");
    } else if (st.how !== "anti" && st.how !== "semi") {
      const sameKeys = st.right_on.filter((r, i) => st.left_on[i] === r);
      rc.forEach((c) => {
        if (sameKeys.includes(c)) return;
        cols.push(cols.includes(c) ? `${c}_${st.source}` : c);
      });
    }
  });
  return cols;
}

const SYN: Record<string, string> = { cust: "customer", acct: "account", ac: "account", a: "account", no: "number", num: "number", nbr: "number", txn: "transaction", br: "branch", amt: "amount" };
export const normName = (n: string) =>
  n.replace(/([a-z])([A-Z])/g, "$1 $2").toLowerCase().split(/[^a-z0-9]+/).filter(Boolean).map((t) => SYN[t] ?? t).join("");

/** Guess join keys between two column lists by normalized name; prefer id/number/code columns. */
export function guessKeys(left: string[], right: string[]): [string, string] | null {
  const pairs: [string, string, number][] = [];
  for (const l of left) for (const r of right) {
    const nl = normName(l), nr = normName(r);
    let score = nl === nr ? 3 : nl.endsWith(nr) || nr.endsWith(nl) ? (Math.min(nl.length, nr.length) >= 4 ? 2 : 0) : 0;
    if (!score) continue;
    if (/(id|number|code|no)$/i.test(nr)) score += 2;
    pairs.push([l, r, score]);
  }
  pairs.sort((a, b) => b[2] - a[2]);
  return pairs[0] ? [pairs[0][0], pairs[0][1]] : null;
}

export function cleanSpec(spec: Spec): Spec {
  return {
    ...spec,
    sources: spec.sources.map((s) => ({
      ...s,
      rename: Object.fromEntries(Object.entries(s.rename ?? {}).filter(([k, v]) => v && v !== k)),
      filters: (s.filters ?? []).filter((f) => f.column),
    })),
  };
}
