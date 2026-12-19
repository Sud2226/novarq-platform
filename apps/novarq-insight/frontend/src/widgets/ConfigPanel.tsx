import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Sigma, Trash2, X } from "lucide-react";
import { useState } from "react";
import { Button, Field, Input, Select, Textarea, cn, useToast } from "../components/ui";
import { api } from "../lib/api";
import { GRAINS } from "../lib/dates";
import type { Column, Dataset, FilterSpec, Widget, WidgetConfig, WidgetType } from "../lib/types";
import { smartConfig } from "./defaults";
import { AGGS, PALETTES, WIDGETS, WIDGET_MAP } from "./registry";

const OPS = [
  { key: "eq", label: "is" },
  { key: "neq", label: "is not" },
  { key: "in", label: "is any of" },
  { key: "contains", label: "contains" },
  { key: "gt", label: ">" },
  { key: "gte", label: "≥" },
  { key: "lt", label: "<" },
  { key: "lte", label: "≤" },
  { key: "not_null", label: "is not empty" },
  { key: "is_null", label: "is empty" },
];

function Section({ title, children, right }: { title: string; children: React.ReactNode; right?: React.ReactNode }) {
  return (
    <div className="border-b border-slate-100 px-4 py-3.5">
      <div className="mb-2.5 flex items-center justify-between">
        <h4 className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">{title}</h4>
        {right}
      </div>
      <div className="space-y-2.5">{children}</div>
    </div>
  );
}

const colIcon = (c: Column) => (c.data_type === "date" ? "📅" : c.data_type === "number" || c.data_type === "integer" ? "#" : c.data_type === "boolean" ? "◐" : "Aa");

export function ConfigPanel({ widget, datasets, onChange, onClose }: { widget: Widget; datasets: Dataset[]; onChange: (w: Widget) => void; onClose: () => void }) {
  const cfg = widget.config;
  const def = WIDGET_MAP[widget.widget_type];
  const ds = datasets.find((d) => d.id === cfg.dataset_id);
  const detail = useQuery({ queryKey: ["dataset", cfg.dataset_id], queryFn: () => api<Dataset>(`/api/datasets/${cfg.dataset_id}`), enabled: !!cfg.dataset_id });
  const columns = detail.data?.columns || ds?.columns || [];
  const calcs = detail.data?.calculated_fields || [];
  const set = (patch: Partial<WidgetConfig>) => onChange({ ...widget, config: { ...cfg, ...patch } });
  const dims = cfg.dimensions || [];
  const measures = cfg.measures || [];
  const filters = cfg.filters || [];
  const numeric = columns.filter((c) => c.data_type === "number" || c.data_type === "integer");
  const dateCols = columns.filter((c) => c.data_type === "date");
  const dataless = widget.widget_type === "text" || widget.widget_type === "image";

  const changeType = (t: WidgetType) => {
    const nd = WIDGET_MAP[t];
    const next: WidgetConfig = { ...cfg, dimensions: dims.slice(0, nd.dims[1]), measures: measures.slice(0, Math.max(nd.measures[1], 0)) };
    onChange({ ...widget, widget_type: t, config: next });
  };

  const pickDataset = (id: string) => {
    const d = datasets.find((x) => x.id === id);
    if (!d) return set({ dataset_id: undefined });
    onChange({ ...widget, dataset_id: d.id, title: widget.title || d.name, config: smartConfig(widget.widget_type, d, cfg) });
  };

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
        <div className="flex items-center gap-2 font-semibold text-navy-900">
          <def.icon className="size-4 text-brand-600" /> {def.label}
        </div>
        <button onClick={onClose} className="rounded p-1 text-slate-400 hover:bg-slate-100" aria-label="Close panel">
          <X className="size-4" />
        </button>
      </div>
      <div className="flex-1 overflow-y-auto scrollbar-thin">
        <Section title="General">
          <Field label="Title">
            <Input value={widget.title} onChange={(e) => onChange({ ...widget, title: e.target.value })} />
          </Field>
          <Field label="Description">
            <Input value={widget.description} onChange={(e) => onChange({ ...widget, description: e.target.value })} placeholder="Optional subtitle" />
          </Field>
          <Field label="Visual type">
            <Select value={widget.widget_type} onChange={(e) => changeType(e.target.value as WidgetType)}>
              {WIDGETS.filter((w) => (dataless ? w.group === "Content" : w.group !== "Content")).map((w) => (
                <option key={w.type} value={w.type}>
                  {w.label}
                </option>
              ))}
            </Select>
          </Field>
        </Section>

        {widget.widget_type === "text" && (
          <Section title="Content">
            <Textarea rows={8} value={cfg.content || ""} onChange={(e) => set({ content: e.target.value })} placeholder="Write commentary, headings or notes…" />
          </Section>
        )}
        {widget.widget_type === "image" && (
          <Section title="Image">
            <Field label="Image URL">
              <Input value={cfg.url || ""} onChange={(e) => set({ url: e.target.value })} placeholder="https://…/logo.png" />
            </Field>
            <Field label="Fit">
              <Select value={cfg.fit || "contain"} onChange={(e) => set({ fit: e.target.value })}>
                <option value="contain">Contain</option>
                <option value="cover">Cover</option>
              </Select>
            </Field>
          </Section>
        )}

        {!dataless && (
          <>
            <Section title="Data">
              <Field label="Dataset">
                <Select value={cfg.dataset_id || ""} onChange={(e) => pickDataset(e.target.value)}>
                  <option value="">Choose a dataset…</option>
                  {datasets.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.name} ({d.row_count.toLocaleString()} rows)
                    </option>
                  ))}
                </Select>
              </Field>
              {cfg.dataset_id && dateCols.length > 0 && (
                <Field label="Date field for dashboard date filter">
                  <Select value={cfg.date_column || ""} onChange={(e) => set({ date_column: e.target.value || undefined })}>
                    {dateCols.map((c) => (
                      <option key={c.name}>{c.name}</option>
                    ))}
                  </Select>
                </Field>
              )}
            </Section>

            {cfg.dataset_id && def.dims[1] > 0 && (
              <Section
                title={widget.widget_type === "table" ? "Group by (optional)" : "Dimensions"}
                right={dims.length < def.dims[1] && <AddBtn onClick={() => set({ dimensions: [...dims, { column: columns.find((c) => c.semantic_type === "categorical")?.name || columns[0]?.name }] })} />}
              >
                {dims.length === 0 && <p className="text-xs text-slate-400">{widget.widget_type === "table" ? "Showing raw records." : "Add what to group by."}</p>}
                {dims.map((d, i) => {
                  const c = columns.find((x) => x.name === d.column);
                  return (
                    <div key={i} className="flex gap-1.5">
                      <Select value={d.column} onChange={(e) => { const nd = [...dims]; const nc = columns.find((x) => x.name === e.target.value); nd[i] = { column: e.target.value, grain: nc?.data_type === "date" ? "month" : null }; set({ dimensions: nd }); }}>
                        {columns.map((c) => (
                          <option key={c.name} value={c.name}>
                            {colIcon(c)} {c.name}
                          </option>
                        ))}
                      </Select>
                      {c?.data_type === "date" && (
                        <Select className="w-32 shrink-0" value={d.grain || ""} onChange={(e) => { const nd = [...dims]; nd[i] = { ...d, grain: e.target.value || null }; set({ dimensions: nd }); }}>
                          {GRAINS.map((g) => (
                            <option key={g.key} value={g.key}>
                              {g.label}
                            </option>
                          ))}
                        </Select>
                      )}
                      {(dims.length > def.dims[0] || widget.widget_type === "table") && <RemoveBtn onClick={() => set({ dimensions: dims.filter((_, j) => j !== i) })} />}
                    </div>
                  );
                })}
              </Section>
            )}

            {cfg.dataset_id && def.measures[1] > 0 && (
              <Section title="Measures" right={measures.length < def.measures[1] && <AddBtn onClick={() => set({ measures: [...measures, numeric[0] ? { column: numeric[0].name, agg: "sum" } : { agg: "count" }] })} />}>
                {measures.length === 0 && <p className="text-xs text-slate-400">Add what to calculate.</p>}
                {measures.map((m, i) => (
                  <div key={i} className="flex gap-1.5">
                    <Select
                      className="w-28 shrink-0"
                      value={m.agg}
                      onChange={(e) => {
                        const nm = [...measures];
                        const agg = e.target.value;
                        nm[i] = agg === "calc" ? { agg, column: calcs[0]?.name } : { ...m, agg, column: agg === "count" ? m.column : m.agg === "calc" ? numeric[0]?.name : m.column };
                        set({ measures: nm });
                      }}
                    >
                      {AGGS.map((a) => (
                        <option key={a.key} value={a.key}>
                          {a.label}
                        </option>
                      ))}
                      {calcs.length > 0 && <option value="calc">Calculated</option>}
                    </Select>
                    <Select
                      value={m.column || ""}
                      onChange={(e) => { const nm = [...measures]; nm[i] = { ...m, column: e.target.value || null }; set({ measures: nm }); }}
                    >
                      {m.agg === "calc" ? (
                        calcs.map((c) => <option key={c.id}>{c.name}</option>)
                      ) : (
                        <>
                          {m.agg === "count" && <option value="">All records</option>}
                          {(["sum", "avg", "median"].includes(m.agg) ? numeric : columns).map((c) => (
                            <option key={c.name} value={c.name}>
                              {colIcon(c)} {c.name}
                            </option>
                          ))}
                        </>
                      )}
                    </Select>
                    {measures.length > def.measures[0] && <RemoveBtn onClick={() => set({ measures: measures.filter((_, j) => j !== i) })} />}
                  </div>
                ))}
                <CalcFieldForm datasetId={cfg.dataset_id} columns={columns} />
              </Section>
            )}

            {cfg.dataset_id && widget.widget_type === "table" && dims.length === 0 && (
              <Section title="Columns">
                <div className="flex max-h-40 flex-wrap gap-1 overflow-y-auto">
                  {columns.map((c) => {
                    const on = !cfg.columns || cfg.columns.includes(c.name);
                    return (
                      <button
                        key={c.name}
                        onClick={() => {
                          const cur = cfg.columns || columns.map((x) => x.name);
                          set({ columns: on ? cur.filter((x) => x !== c.name) : [...cur, c.name] });
                        }}
                        className={cn("rounded-md border px-2 py-0.5 text-[11px]", on ? "border-brand-200 bg-brand-50 text-brand-700" : "border-slate-200 text-slate-400")}
                      >
                        {c.name}
                      </button>
                    );
                  })}
                </div>
              </Section>
            )}

            {cfg.dataset_id && (
              <Section title="Widget filters" right={<AddBtn onClick={() => set({ filters: [...filters, { column: columns[0]?.name, op: "eq", value: "" }] })} />}>
                {filters.length === 0 && <p className="text-xs text-slate-400">Only rows matching these filters are used.</p>}
                {filters.map((f, i) => (
                  <FilterRow key={i} f={f} columns={columns} datasetId={cfg.dataset_id!} onChange={(nf) => { const n = [...filters]; n[i] = nf; set({ filters: n }); }} onRemove={() => set({ filters: filters.filter((_, j) => j !== i) })} />
                ))}
              </Section>
            )}

            {cfg.dataset_id && !["kpi", "gauge", "progress"].includes(widget.widget_type) && (
              <Section title="Sort & limit">
                <div className="flex gap-1.5">
                  <Select value={cfg.sort?.[0]?.field || ""} onChange={(e) => set({ sort: e.target.value ? [{ field: e.target.value, dir: cfg.sort?.[0]?.dir || "desc" }] : [] })}>
                    <option value="">Default order</option>
                    {outputNames(cfg, widget.widget_type).map((n) => (
                      <option key={n}>{n}</option>
                    ))}
                  </Select>
                  <Select className="w-24 shrink-0" value={cfg.sort?.[0]?.dir || "desc"} onChange={(e) => cfg.sort?.[0] && set({ sort: [{ ...cfg.sort[0], dir: e.target.value }] })}>
                    <option value="desc">Desc</option>
                    <option value="asc">Asc</option>
                  </Select>
                </div>
                <Field label="Max rows / categories">
                  <Input type="number" min={1} max={50000} value={cfg.limit ?? ""} placeholder="500" onChange={(e) => set({ limit: e.target.value ? Number(e.target.value) : undefined })} />
                </Field>
              </Section>
            )}

            {["kpi", "gauge", "progress"].includes(widget.widget_type) && (
              <Section title="Number display">
                <Field label="Format">
                  <Select value={cfg.format || ""} onChange={(e) => set({ format: (e.target.value || undefined) as WidgetConfig["format"] })}>
                    <option value="">Automatic</option>
                    <option value="number">Number</option>
                    <option value="currency">Currency</option>
                    <option value="percent">Percent</option>
                  </Select>
                </Field>
                {widget.widget_type === "kpi" && (
                  <Field label="Compare with" hint="Needs a dashboard date range">
                    <Select value={cfg.compare || ""} onChange={(e) => set({ compare: e.target.value || undefined })}>
                      <option value="">No comparison</option>
                      <option value="previous_period">Previous period</option>
                      <option value="previous_year">Same period last year</option>
                    </Select>
                  </Field>
                )}
                <Field label="Target">
                  <Input type="number" value={cfg.target ?? ""} onChange={(e) => set({ target: e.target.value ? Number(e.target.value) : undefined })} />
                </Field>
              </Section>
            )}

            {!["kpi", "table", "pivot"].includes(widget.widget_type) && (
              <Section title="Appearance">
                <Field label="Colour palette">
                  <div className="grid grid-cols-2 gap-1.5">
                    {Object.entries(PALETTES).map(([name, cols]) => (
                      <button key={name} onClick={() => set({ palette: name, color: undefined })} className={cn("rounded-lg border p-1.5 text-left", (cfg.palette || "Corporate") === name && !cfg.color ? "border-brand-500 ring-2 ring-brand-500/20" : "border-slate-200")}>
                        <div className="flex gap-0.5">
                          {cols.slice(0, 6).map((c) => (
                            <span key={c} className="h-3 flex-1 rounded-sm" style={{ background: c }} />
                          ))}
                        </div>
                        <div className="mt-1 text-[10px] text-slate-500">{name}</div>
                      </button>
                    ))}
                  </div>
                </Field>
                <Field label="Primary colour">
                  <div className="flex items-center gap-2">
                    <input type="color" value={cfg.color || PALETTES[cfg.palette || "Corporate"][0]} onChange={(e) => set({ color: e.target.value })} className="h-8 w-12 cursor-pointer rounded border border-slate-200" />
                    {cfg.color && <button className="text-xs text-brand-600" onClick={() => set({ color: undefined })}>Reset</button>}
                  </div>
                </Field>
                <div className="flex flex-wrap gap-x-4 gap-y-1.5 text-xs text-slate-600">
                  <Toggle label="Data labels" on={!!cfg.show_labels} set={(v) => set({ show_labels: v })} />
                  <Toggle label="Legend" on={cfg.show_legend !== false} set={(v) => set({ show_legend: v })} />
                  {["line", "area", "stacked_area"].includes(widget.widget_type) && <Toggle label="Smooth lines" on={cfg.smooth !== false} set={(v) => set({ smooth: v })} />}
                </div>
              </Section>
            )}
          </>
        )}
      </div>
    </div>
  );
}

function outputNames(cfg: WidgetConfig, type: WidgetType): string[] {
  const dims = (cfg.dimensions || []).map((d) => (d.alias ? d.alias : d.grain ? `${d.column} (${d.grain.replace("_", " ")})` : d.column));
  const ms = (cfg.measures || []).map((m) =>
    m.alias ? m.alias : m.agg === "calc" ? m.column || "" : m.agg === "count" && !m.column ? "Count" : `${m.agg.replace("_", " ").replace(/\b\w/g, (s) => s.toUpperCase())} of ${m.column}`,
  );
  if (type === "table" && !dims.length && !ms.length) return cfg.columns || [];
  return [...dims, ...ms];
}

function Toggle({ label, on, set }: { label: string; on: boolean; set: (v: boolean) => void }) {
  return (
    <label className="flex cursor-pointer items-center gap-1.5">
      <input type="checkbox" checked={on} onChange={(e) => set(e.target.checked)} className="accent-brand-600" /> {label}
    </label>
  );
}

const AddBtn = ({ onClick }: { onClick: () => void }) => (
  <button onClick={onClick} className="flex items-center gap-0.5 rounded px-1.5 py-0.5 text-xs font-medium text-brand-600 hover:bg-brand-50">
    <Plus className="size-3" /> Add
  </button>
);
const RemoveBtn = ({ onClick }: { onClick: () => void }) => (
  <button onClick={onClick} className="shrink-0 rounded p-2 text-slate-400 hover:bg-red-50 hover:text-red-600" aria-label="Remove">
    <Trash2 className="size-3.5" />
  </button>
);

function FilterRow({ f, columns, datasetId, onChange, onRemove }: { f: FilterSpec; columns: Column[]; datasetId: string; onChange: (f: FilterSpec) => void; onRemove: () => void }) {
  const col = columns.find((c) => c.name === f.column);
  const values = useQuery({
    queryKey: ["values", datasetId, f.column],
    queryFn: () => api<{ value: unknown; count: number }[]>(`/api/datasets/${datasetId}/columns/${encodeURIComponent(f.column)}/values`),
    enabled: !!f.column && col?.data_type === "string",
  });
  const noValue = f.op === "is_null" || f.op === "not_null";
  return (
    <div className="space-y-1.5 rounded-lg bg-slate-50 p-2">
      <div className="flex gap-1.5">
        <Select value={f.column} onChange={(e) => onChange({ ...f, column: e.target.value, value: "" })}>
          {columns.map((c) => (
            <option key={c.name}>{c.name}</option>
          ))}
        </Select>
        <Select className="w-28 shrink-0" value={f.op} onChange={(e) => onChange({ ...f, op: e.target.value, value: e.target.value === "in" ? [] : "" })}>
          {OPS.map((o) => (
            <option key={o.key} value={o.key}>
              {o.label}
            </option>
          ))}
        </Select>
        <RemoveBtn onClick={onRemove} />
      </div>
      {!noValue &&
        (f.op === "in" && values.data ? (
          <div className="flex max-h-32 flex-wrap gap-1 overflow-y-auto">
            {values.data.map((v) => {
              const arr = (Array.isArray(f.value) ? f.value : []) as unknown[];
              const on = arr.includes(v.value);
              return (
                <button key={String(v.value)} onClick={() => onChange({ ...f, value: on ? arr.filter((x) => x !== v.value) : [...arr, v.value] })} className={cn("rounded border px-1.5 py-0.5 text-[11px]", on ? "border-brand-300 bg-brand-50 text-brand-700" : "border-slate-200 bg-white text-slate-600")}>
                  {String(v.value ?? "(blank)")}
                </button>
              );
            })}
          </div>
        ) : values.data && (f.op === "eq" || f.op === "neq") ? (
          <Select value={String(f.value ?? "")} onChange={(e) => onChange({ ...f, value: e.target.value })}>
            <option value="">Choose a value…</option>
            {values.data.map((v) => (
              <option key={String(v.value)} value={String(v.value ?? "")}>
                {String(v.value ?? "(blank)")} ({v.count})
              </option>
            ))}
          </Select>
        ) : (
          <Input type={col?.data_type === "date" ? "date" : col?.data_type === "number" || col?.data_type === "integer" ? "number" : "text"} value={String(f.value ?? "")} onChange={(e) => onChange({ ...f, value: e.target.value })} placeholder="Value" />
        ))}
    </div>
  );
}

function CalcFieldForm({ datasetId, columns }: { datasetId: string; columns: Column[] }) {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [expr, setExpr] = useState("");
  const qc = useQueryClient();
  const toast = useToast();
  const m = useMutation({
    mutationFn: () => api(`/api/datasets/${datasetId}/calculated-fields`, { body: { name, expression: expr } }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["dataset", datasetId] });
      toast(`Calculated field “${name}” created. Pick “Calculated” as the aggregation to use it.`);
      setOpen(false);
      setName("");
      setExpr("");
    },
  });
  if (!open)
    return (
      <button onClick={() => setOpen(true)} className="flex items-center gap-1 text-xs font-medium text-brand-600 hover:underline">
        <Sigma className="size-3.5" /> New calculated field
      </button>
    );
  return (
    <div className="space-y-2 rounded-lg border border-brand-100 bg-brand-50/40 p-2.5">
      <Input placeholder="Name, e.g. Gross Profit" value={name} onChange={(e) => setName(e.target.value)} />
      <Textarea rows={2} placeholder="SUM([Revenue]) - SUM([Cost])" value={expr} onChange={(e) => setExpr(e.target.value)} className="font-mono text-xs" />
      <div className="flex flex-wrap gap-1">
        {columns.filter((c) => c.data_type === "number" || c.data_type === "integer").slice(0, 8).map((c) => (
          <button key={c.name} onClick={() => setExpr((e) => `${e}[${c.name}]`)} className="rounded bg-white px-1.5 py-0.5 text-[10px] text-slate-600 ring-1 ring-slate-200">
            [{c.name}]
          </button>
        ))}
      </div>
      <p className="text-[10px] leading-snug text-slate-500">Functions: SUM, AVG, MIN, MAX, COUNT, COUNTD, ROUND, ABS, NULLIF, COALESCE. Example margin: (SUM([Revenue]) - SUM([Cost])) / NULLIF(SUM([Revenue]), 0)</p>
      {m.error && <p className="text-xs text-red-600">{(m.error as Error).message}</p>}
      <div className="flex justify-end gap-1.5">
        <Button size="sm" variant="ghost" onClick={() => setOpen(false)}>
          Cancel
        </Button>
        <Button size="sm" loading={m.isPending} disabled={!name || !expr} onClick={() => m.mutate()}>
          Save field
        </Button>
      </div>
    </div>
  );
}
