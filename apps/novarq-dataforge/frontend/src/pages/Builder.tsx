import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Background, Controls, Handle, MarkerType, Position, ReactFlow, type Connection, type Edge, type Node, type NodeProps } from "@xyflow/react";
import { ArrowDown, ArrowUp, ChevronDown, ChevronRight, Eye, GripVertical, Play, Plus, Save, Trash2, X } from "lucide-react";
import { api, fmtNum } from "../api";
import type { Dedupe, RowFilter, SheetInfo, SourceSpec, Spec, StepSpec, Template } from "../types";
import { StaticGrid } from "../components/DataGrid";
import { ErrorBox, Page, Warn } from "../components/ui";
import { aliasFor, cleanSpec, emptySpec, guessKeys, masterColumns, newStep, sourceColumns } from "../spec-utils";

type OutCol = { source: string; name: string; include: boolean };

export default function Builder() {
  const { templateId } = useParams();
  const nav = useNavigate();
  const [sheets, setSheets] = useState<SheetInfo[]>([]);
  const [spec, setSpec] = useState<Spec>(emptySpec());
  const [tpl, setTpl] = useState<{ id?: string; name: string; description: string; version?: number }>({ name: "", description: "" });
  const [err, setErr] = useState<string | null>(null);
  const [okMsg, setOkMsg] = useState<string | null>(null);
  const [preview, setPreview] = useState<{ columns: any[]; rows: any[]; warnings: string[]; elapsed_ms: number } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [outCols, setOutCols] = useState<OutCol[]>([]);
  const [colsErr, setColsErr] = useState<string | null>(null);

  const sheetMap = useMemo(() => new Map(sheets.map((s) => [s.id, s])), [sheets]);

  useEffect(() => { api.get<SheetInfo[]>("/api/sheets").then(setSheets).catch((e) => setErr(e.message)); }, []);
  useEffect(() => {
    if (!templateId) return;
    api.get<Template>(`/api/templates/${templateId}`).then((t) => {
      setSpec(t.config); setTpl({ id: t.id, name: t.name, description: t.description, version: t.version });
      if (t.config.output.columns) setOutCols(t.config.output.columns.map((c) => ({ source: c.source, name: c.name || c.source, include: true })));
    }).catch((e) => setErr(e.message));
  }, [templateId]);

  const update = (fn: (s: Spec) => Spec) => setSpec((s) => fn(structuredClone(s)));

  // ---- available output columns from the server (authoritative), merged with the user's layout
  const structureKey = JSON.stringify({ b: spec.base, s: spec.sources, st: spec.steps, d: spec.dedupe });
  useEffect(() => {
    if (!spec.base || !spec.sources.length) { setOutCols([]); return; }
    const t = setTimeout(async () => {
      try {
        const r = await api.post<{ columns: { name: string }[] }>("/api/consolidation/columns", { spec: cleanSpec({ ...spec, output: { ...spec.output, columns: null, sort: [] } }) });
        const avail = r.columns.map((c) => c.name);
        setColsErr(null);
        setOutCols((prev) => {
          const kept = prev.filter((p) => avail.includes(p.source));
          const fresh = avail.filter((a) => !kept.some((k) => k.source === a)).map((a) => ({ source: a, name: a, include: true }));
          return [...kept, ...fresh];
        });
      } catch (e: any) { setColsErr(e.message); }
    }, 400);
    return () => clearTimeout(t);
  }, [structureKey]); // eslint-disable-line react-hooks/exhaustive-deps

  const finalSpec = (): Spec => {
    const s = cleanSpec(spec);
    const inc = outCols.filter((c) => c.include);
    s.output.columns = inc.length ? inc.map((c) => ({ source: c.source, name: c.name !== c.source ? c.name : null })) : null;
    s.output.sort = s.output.sort.filter((c) => inc.some((o) => o.source === c));
    return s;
  };

  const run = async (what: "preview" | "save" | "run") => {
    setErr(null); setOkMsg(null); setBusy(what);
    try {
      const s = finalSpec();
      if (what === "preview") {
        setPreview(await api.post("/api/consolidation/preview", { spec: s, rows: 200 }));
      } else if (what === "save") {
        if (!tpl.name.trim()) throw new Error("Give the template a name first");
        const body = { name: tpl.name, description: tpl.description, config: s };
        const t = tpl.id ? await api.put<Template>(`/api/templates/${tpl.id}`, body) : await api.post<Template>("/api/templates", body);
        setTpl({ id: t.id, name: t.name, description: t.description, version: t.version });
        setOkMsg(`Saved “${t.name}” as version ${t.version}`);
        if (!tpl.id) nav(`/mapping/${t.id}`, { replace: true });
      } else {
        const r = await api.post<{ job_id: string }>("/api/consolidation/run", { spec: s, template_id: tpl.id, name: tpl.name || "Ad-hoc consolidation" });
        nav(`/jobs/${r.job_id}`);
      }
    } catch (e: any) { setErr(e.message); } finally { setBusy(null); }
  };

  const addSource = (sheetId: string) => {
    const sh = sheetMap.get(sheetId); if (!sh) return;
    update((s) => {
      const alias = aliasFor(sh.name, s.sources.map((x) => x.alias));
      s.sources.push({ alias, sheet_id: sheetId, columns: null, rename: {}, filters: [] });
      if (!s.base) s.base = alias;
      else {
        const left = masterColumns(s, sheetMap, s.steps.length);
        const k = guessKeys(left, sh.columns.map((c) => c.name));
        s.steps.push(k ? newStep(alias, [k[0]], [k[1]]) : newStep(alias));
      }
      return s;
    });
  };

  const removeSource = (alias: string) => update((s) => {
    s.sources = s.sources.filter((x) => x.alias !== alias);
    s.steps = s.steps.filter((x) => x.source !== alias);
    if (s.base === alias) { s.base = s.sources[0]?.alias ?? ""; s.steps = s.steps.filter((x) => x.source !== s.base); }
    return s;
  });

  const renameAlias = (old: string, nu: string) => update((s) => {
    if (!nu || s.sources.some((x) => x.alias === nu)) return s;
    s.sources.forEach((x) => { if (x.alias === old) x.alias = nu; });
    s.steps.forEach((x) => { if (x.source === old) x.source = nu; });
    if (s.base === old) s.base = nu;
    return s;
  });

  const unused = sheets.filter((sh) => !spec.sources.some((s) => s.sheet_id === sh.id));

  return (
    <Page title={tpl.id ? `Data Mapping · ${tpl.name}` : "Data Mapping"} subtitle="Pick source sheets, connect them, shape the master structure, preview, then run or save as a reusable template."
      actions={<>
        <button className="btn-secondary" disabled={!spec.base || !!busy} onClick={() => run("preview")}><Eye size={14} /> {busy === "preview" ? "Previewing…" : "Preview"}</button>
        <button className="btn-secondary" disabled={!spec.base || !!busy} onClick={() => run("save")}><Save size={14} /> {tpl.id ? "Save new version" : "Save template"}</button>
        <button className="btn-primary" disabled={!spec.base || !!busy} onClick={() => run("run")}><Play size={14} /> Run consolidation</button>
      </>}>
      <ErrorBox error={err} />
      {okMsg && <div className="rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800 text-sm px-3 py-2 mb-2">{okMsg}</div>}

      <div className="card p-4 mb-4 grid md:grid-cols-[1fr_2fr] gap-3">
        <label><div className="label mb-1">Template name</div><input className="input w-full" value={tpl.name} placeholder="e.g. Loan Portfolio Master" onChange={(e) => setTpl({ ...tpl, name: e.target.value })} /></label>
        <label><div className="label mb-1">Description</div><input className="input w-full" value={tpl.description} onChange={(e) => setTpl({ ...tpl, description: e.target.value })} /></label>
      </div>

      {/* ---------------- step 1: sources */}
      <Section n={1} title="Source sheets" hint="The first source is the base (driving) table. Expand a source to pick columns, rename, filter rows, dedupe or aggregate (e.g. sum payments per loan).">
        <div className="space-y-2">
          {spec.sources.map((s, i) => (
            <SourceCard key={i} s={s} sheet={sheetMap.get(s.sheet_id)} isBase={spec.base === s.alias}
              onBase={() => update((x) => { x.base = s.alias; x.steps = x.steps.filter((st) => st.source !== s.alias); if (!x.steps.some((st) => st.source === s.alias)) { /* old base becomes a join */ } return x; })}
              onAlias={(a) => renameAlias(s.alias, a)} onRemove={() => removeSource(s.alias)}
              onChange={(ns) => update((x) => { x.sources[i] = ns; return x; })} />
          ))}
        </div>
        <div className="mt-3 flex items-center gap-2">
          <select className="input min-w-96" value="" onChange={(e) => e.target.value && addSource(e.target.value)}>
            <option value="">+ Add a source sheet…</option>
            {unused.map((sh) => <option key={sh.id} value={sh.id}>{sh.dataset_name} › {sh.name} ({fmtNum(sh.row_count)} rows)</option>)}
          </select>
          {!sheets.length && <span className="text-sm text-slate-500">Upload files first.</span>}
        </div>
      </Section>

      {/* ---------------- step 2: relationships */}
      {spec.sources.length > 1 && (
        <Section n={2} title="Relationships" hint="Drag from one box's right handle to another box to create a join; keys are suggested from matching column names. Steps run top to bottom.">
          <RelationshipCanvas spec={spec} sheetMap={sheetMap} onConnect={(from, to) => update((x) => {
            if (to === x.base || x.steps.some((st) => st.source === to)) return x;
            const left = masterColumns(x, sheetMap, x.steps.length);
            const src = x.sources.find((y) => y.alias === to)!;
            const k = guessKeys(left, sourceColumns(src, sheetMap.get(src.sheet_id)));
            x.steps.push(k ? newStep(to, [k[0]], [k[1]]) : newStep(to)); void from;
            return x;
          })} />
          <div className="space-y-2 mt-3">
            {spec.steps.map((st, i) => (
              <StepEditor key={i} i={i} st={st} spec={spec} sheetMap={sheetMap} count={spec.steps.length}
                onChange={(ns) => update((x) => { x.steps[i] = ns; return x; })}
                onMove={(d) => update((x) => { const [m] = x.steps.splice(i, 1); x.steps.splice(i + d, 0, m); return x; })}
                onRemove={() => update((x) => { x.steps.splice(i, 1); return x; })} />
            ))}
            {spec.sources.filter((s) => s.alias !== spec.base && !spec.steps.some((st) => st.source === s.alias)).map((s) => (
              <Warn key={s.alias}>Source <b>{s.alias}</b> is not connected. <button className="underline" onClick={() => update((x) => { x.steps.push(newStep(s.alias)); return x; })}>Add a join step</button></Warn>
            ))}
          </div>
        </Section>
      )}

      {/* ---------------- step 3: output */}
      {spec.base && (
        <Section n={3} title="Master output structure" hint="Drag rows to reorder, untick to exclude, type to rename. This is the column layout of the final Master sheet.">
          <ErrorBox error={colsErr} />
          <div className="grid lg:grid-cols-[minmax(0,1fr)_340px] gap-4">
            <OutputColumns cols={outCols} setCols={setOutCols} />
            <OutputSettings spec={spec} cols={outCols.filter((c) => c.include)} update={update} />
          </div>
        </Section>
      )}

      {preview && (
        <Section n={4} title={`Preview · first ${preview.rows.length} base rows`} hint={`Computed in ${preview.elapsed_ms} ms against the full related sources.`}>
          {preview.warnings.map((w) => <Warn key={w}>{w}</Warn>)}
          <StaticGrid columns={preview.columns} rows={preview.rows} />
        </Section>
      )}
    </Page>
  );
}

function Section({ n, title, hint, children }: { n: number; title: string; hint?: string; children: React.ReactNode }) {
  return (
    <section className="card p-4 mb-4">
      <div className="flex items-start gap-3 mb-3">
        <div className="size-6 rounded-full bg-ink text-white text-xs grid place-items-center shrink-0">{n}</div>
        <div><div className="font-semibold">{title}</div>{hint && <div className="text-xs text-slate-500">{hint}</div>}</div>
      </div>
      {children}
    </section>
  );
}

// ======================================================================= source card
function SourceCard({ s, sheet, isBase, onBase, onAlias, onRemove, onChange }: {
  s: SourceSpec; sheet?: SheetInfo; isBase: boolean; onBase: () => void; onAlias: (a: string) => void; onRemove: () => void; onChange: (s: SourceSpec) => void;
}) {
  const [open, setOpen] = useState(false);
  const [alias, setAlias] = useState(s.alias);
  useEffect(() => setAlias(s.alias), [s.alias]);
  if (!sheet) return <ErrorBox error={`Source ${s.alias}: its sheet no longer exists (file deleted?). Remove it or re-add the file.`} />;
  const all = sheet.columns.map((c) => c.name);
  const selected = s.columns ?? all;
  const setCols = (cols: string[]) => onChange({ ...s, columns: cols.length === all.length && cols.every((c, i) => c === all[i]) ? null : cols });
  const extras = [s.filters?.length && `${s.filters.length} filter(s)`, s.row_range && "row range", s.dedupe && "dedupe", s.aggregate && "aggregated"].filter(Boolean);
  return (
    <div className={`rounded-lg border ${isBase ? "border-blue-300 bg-blue-50/30" : "border-slate-200"}`}>
      <div className="flex items-center gap-3 px-3 py-2">
        <button className="btn-ghost px-1" onClick={() => setOpen(!open)}>{open ? <ChevronDown size={16} /> : <ChevronRight size={16} />}</button>
        <input className="input w-36 font-mono text-xs" value={alias} onChange={(e) => setAlias(e.target.value.replace(/[^A-Za-z0-9_]/g, ""))} onBlur={() => alias !== s.alias && onAlias(alias)} title="Alias used in relationships" />
        <div className="text-sm"><b>{sheet.dataset_name}</b> › {sheet.name} <span className="text-slate-500">· {fmtNum(sheet.row_count)} rows · {selected.length}/{all.length} columns</span>
          {extras.length > 0 && <span className="text-xs text-blue-700 ml-2">{extras.join(" · ")}</span>}</div>
        <label className="ml-auto text-xs flex items-center gap-1.5 cursor-pointer"><input type="radio" checked={isBase} onChange={onBase} /> Base</label>
        <button className="btn-danger" onClick={onRemove}><Trash2 size={14} /></button>
      </div>
      {open && (
        <div className="border-t border-slate-200 p-3 grid xl:grid-cols-2 gap-4">
          <div>
            <div className="flex items-center mb-1"><div className="label">Columns</div>
              <button className="text-xs text-accent ml-auto" onClick={() => setCols(all)}>All</button>
              <button className="text-xs text-accent ml-3" onClick={() => setCols([])}>None</button></div>
            <div className="max-h-72 overflow-auto border border-slate-200 rounded-lg divide-y divide-slate-100">
              {sheet.columns.map((c) => {
                const on = selected.includes(c.name);
                return (
                  <div key={c.name} className="flex items-center gap-2 px-2 py-1 text-sm">
                    <input type="checkbox" checked={on} onChange={() => setCols(on ? selected.filter((x) => x !== c.name) : all.filter((x) => selected.includes(x) || x === c.name))} />
                    <span className="w-44 truncate" title={c.name}>{c.name}</span>
                    <span className="text-[11px] text-slate-400 w-16">{c.logical_type}</span>
                    <input className="input py-0.5 text-xs flex-1" placeholder="rename to…" disabled={!on} value={s.rename?.[c.name] ?? ""}
                      onChange={(e) => onChange({ ...s, rename: { ...(s.rename ?? {}), [c.name]: e.target.value } })} />
                  </div>
                );
              })}
            </div>
          </div>
          <div className="space-y-4">
            <Filters cols={all} filters={s.filters ?? []} onChange={(f) => onChange({ ...s, filters: f })} />
            <div>
              <div className="label mb-1">Row range (sheet row numbers)</div>
              <div className="flex items-center gap-2 text-sm">
                <input className="input w-28" type="number" placeholder="from" value={s.row_range?.start ?? ""} onChange={(e) => onChange({ ...s, row_range: { ...(s.row_range ?? {}), start: e.target.value ? Number(e.target.value) : null } })} />
                to <input className="input w-28" type="number" placeholder="to" value={s.row_range?.end ?? ""} onChange={(e) => onChange({ ...s, row_range: { ...(s.row_range ?? {}), end: e.target.value ? Number(e.target.value) : null } })} />
                {s.row_range && <button className="btn-ghost" onClick={() => onChange({ ...s, row_range: null })}><X size={13} /></button>}
              </div>
            </div>
            <DedupeEditor cols={selected.map((c) => s.rename?.[c] || c)} value={s.dedupe ?? null} onChange={(d) => onChange({ ...s, dedupe: d })} />
            <AggregateEditor cols={selected.map((c) => s.rename?.[c] || c)} s={s} onChange={onChange} />
          </div>
        </div>
      )}
    </div>
  );
}

const OPS: [RowFilter["op"], string][] = [["eq", "="], ["ne", "≠"], ["gt", ">"], ["gte", "≥"], ["lt", "<"], ["lte", "≤"], ["in", "in list"], ["not_in", "not in list"], ["contains", "contains"], ["starts_with", "starts with"], ["ends_with", "ends with"], ["between", "between"], ["is_null", "is blank"], ["not_null", "is not blank"]];

function Filters({ cols, filters, onChange }: { cols: string[]; filters: RowFilter[]; onChange: (f: RowFilter[]) => void }) {
  return (
    <div>
      <div className="flex items-center mb-1"><div className="label">Row filters (all must match)</div>
        <button className="text-xs text-accent ml-auto" onClick={() => onChange([...filters, { column: cols[0], op: "eq", value: "" }])}><Plus size={12} className="inline" /> Add</button></div>
      {filters.map((f, i) => (
        <div key={i} className="flex gap-1.5 mb-1.5">
          <select className="input flex-1" value={f.column} onChange={(e) => onChange(filters.map((x, j) => j === i ? { ...x, column: e.target.value } : x))}>{cols.map((c) => <option key={c}>{c}</option>)}</select>
          <select className="input w-32" value={f.op} onChange={(e) => onChange(filters.map((x, j) => j === i ? { ...x, op: e.target.value as RowFilter["op"] } : x))}>{OPS.map(([o, l]) => <option key={o} value={o}>{l}</option>)}</select>
          {!["is_null", "not_null"].includes(f.op) && <input className="input flex-1" placeholder={f.op === "between" ? "low,high" : f.op.includes("in") ? "a,b,c" : "value"} value={f.value ?? ""} onChange={(e) => onChange(filters.map((x, j) => j === i ? { ...x, value: e.target.value } : x))} />}
          <button className="btn-ghost px-1" onClick={() => onChange(filters.filter((_, j) => j !== i))}><X size={13} /></button>
        </div>
      ))}
    </div>
  );
}

function DedupeEditor({ cols, value, onChange, title = "Duplicates" }: { cols: string[]; value: Dedupe | null; onChange: (d: Dedupe | null) => void; title?: string }) {
  return (
    <div>
      <label className="flex items-center gap-2 label mb-1"><input type="checkbox" checked={!!value} onChange={(e) => onChange(e.target.checked ? { keys: [], action: "keep_first" } : null)} /> {title}</label>
      {value && (
        <div className="space-y-1.5 text-sm">
          <select className="input w-full" value={value.action} onChange={(e) => onChange({ ...value, action: e.target.value as Dedupe["action"] })}>
            <option value="keep_first">Remove duplicates, keep first</option><option value="keep_last">Remove duplicates, keep last</option>
            <option value="drop_all">Drop every duplicated record</option><option value="flag">Keep all, add Is_Duplicate flag</option>
          </select>
          <MultiPick options={cols} value={value.keys} onChange={(k) => onChange({ ...value, keys: k })} placeholder="Key columns (none = entire row must match)" />
          <div className="text-xs text-slate-500">Duplicates are always listed in an exception sheet.</div>
        </div>
      )}
    </div>
  );
}

function AggregateEditor({ cols, s, onChange }: { cols: string[]; s: SourceSpec; onChange: (s: SourceSpec) => void }) {
  const a = s.aggregate;
  return (
    <div>
      <label className="flex items-center gap-2 label mb-1"><input type="checkbox" checked={!!a} onChange={(e) => onChange({ ...s, aggregate: e.target.checked ? { group_by: [cols[0]], measures: [] } : null })} /> Aggregate (one row per key)</label>
      {a && (
        <div className="space-y-1.5 text-sm">
          <MultiPick options={cols} value={a.group_by} onChange={(g) => onChange({ ...s, aggregate: { ...a, group_by: g } })} placeholder="Group by" />
          {a.measures.map((m, i) => (
            <div key={i} className="flex gap-1.5">
              <select className="input w-24" value={m.fn} onChange={(e) => { const ms = [...a.measures]; ms[i] = { ...m, fn: e.target.value as any }; onChange({ ...s, aggregate: { ...a, measures: ms } }); }}>
                {["sum", "count", "min", "max", "mean", "first", "last", "n_unique"].map((f) => <option key={f}>{f}</option>)}</select>
              <select className="input flex-1" value={m.column} onChange={(e) => { const ms = [...a.measures]; ms[i] = { ...m, column: e.target.value }; onChange({ ...s, aggregate: { ...a, measures: ms } }); }}>{cols.map((c) => <option key={c}>{c}</option>)}</select>
              <input className="input w-36" placeholder="as" value={m.alias ?? ""} onChange={(e) => { const ms = [...a.measures]; ms[i] = { ...m, alias: e.target.value || null }; onChange({ ...s, aggregate: { ...a, measures: ms } }); }} />
              <button className="btn-ghost px-1" onClick={() => onChange({ ...s, aggregate: { ...a, measures: a.measures.filter((_, j) => j !== i) } })}><X size={13} /></button>
            </div>
          ))}
          <button className="text-xs text-accent" onClick={() => onChange({ ...s, aggregate: { ...a, measures: [...a.measures, { column: cols[0], fn: "sum" }] } })}><Plus size={12} className="inline" /> Add measure</button>
        </div>
      )}
    </div>
  );
}

function MultiPick({ options, value, onChange, placeholder }: { options: string[]; value: string[]; onChange: (v: string[]) => void; placeholder: string }) {
  return (
    <div className="flex flex-wrap gap-1 items-center rounded-lg border border-slate-300 p-1 min-h-9 bg-white">
      {value.map((v) => <span key={v} className="badge bg-blue-50 text-blue-800">{v}<button className="ml-1" onClick={() => onChange(value.filter((x) => x !== v))}><X size={11} /></button></span>)}
      <select className="text-sm outline-none flex-1 min-w-32 bg-transparent" value="" onChange={(e) => e.target.value && onChange([...value, e.target.value])}>
        <option value="">{value.length ? "+ add" : placeholder}</option>
        {options.filter((o) => !value.includes(o)).map((o) => <option key={o}>{o}</option>)}
      </select>
    </div>
  );
}

// ======================================================================= relationship canvas
function SourceNode({ data }: NodeProps) {
  const d = data as { alias: string; label: string; rows: number; base: boolean };
  return (
    <div className={`rounded-lg border-2 bg-white px-3 py-2 shadow-sm min-w-44 ${d.base ? "border-blue-500" : "border-slate-300"}`}>
      <Handle type="target" position={Position.Left} className="!bg-slate-400 !size-2.5" />
      <div className="font-mono text-xs text-blue-700">{d.alias}{d.base && " · base"}</div>
      <div className="text-xs font-medium truncate max-w-48">{d.label}</div>
      <div className="text-[11px] text-slate-500">{fmtNum(d.rows)} rows</div>
      <Handle type="source" position={Position.Right} className="!bg-blue-500 !size-2.5" />
    </div>
  );
}
const nodeTypes = { src: SourceNode };

function RelationshipCanvas({ spec, sheetMap, onConnect }: { spec: Spec; sheetMap: Map<string, SheetInfo>; onConnect: (from: string, to: string) => void }) {
  const order = [spec.base, ...spec.steps.map((s) => s.source), ...spec.sources.map((s) => s.alias)].filter((a, i, arr) => a && arr.indexOf(a) === i);
  const nodes: Node[] = order.map((a, i) => {
    const s = spec.sources.find((x) => x.alias === a);
    const sh = sheetMap.get(s?.sheet_id ?? "");
    const position = i === 0 ? { x: 0, y: Math.max(0, (order.length - 2) * 45) } : { x: 340, y: (i - 1) * 95 };
    return { id: a, type: "src", position, data: { alias: a, label: sh ? `${sh.dataset_name} › ${sh.name}` : "missing", rows: sh?.row_count ?? 0, base: a === spec.base } };
  });
  const edges: Edge[] = spec.steps.map((st, i) => ({
    id: `e${i}`, source: spec.base, target: st.source,
    label: st.type === "append" ? `${i + 1}. append` : `${i + 1}. ${st.how} · ${st.left_on.join("+") || "?"} = ${st.right_on.join("+") || "?"}`,
    labelStyle: { fontSize: 10 }, labelBgStyle: { fill: "#f8fafc" },
    style: { strokeDasharray: st.type === "append" ? "6 4" : undefined, stroke: st.left_on.length || st.type === "append" ? "#2563eb" : "#f59e0b", strokeWidth: 1.5 },
    markerEnd: { type: MarkerType.ArrowClosed, color: "#2563eb" },
  }));
  const key = JSON.stringify([order, edges.map((e) => e.label), spec.base]);
  const connect = useCallback((c: Connection) => { if (c.source && c.target && c.source !== c.target) onConnect(c.source, c.target); }, [onConnect]);
  // Uncontrolled flow (defaultNodes): React Flow owns measuring and dragging; we remount when the structure changes.
  return (
    <div className="h-80 rounded-lg border border-slate-200 bg-slate-50">
      <ReactFlow key={key} defaultNodes={nodes} defaultEdges={edges} nodeTypes={nodeTypes} onConnect={connect} fitView fitViewOptions={{ padding: 0.15 }}
        proOptions={{ hideAttribution: true }}>
        <Background gap={16} color="#e2e8f0" /><Controls showInteractive={false} />
      </ReactFlow>
    </div>
  );
}

// ======================================================================= step editor
function StepEditor({ i, st, spec, sheetMap, count, onChange, onMove, onRemove }: {
  i: number; st: StepSpec; spec: Spec; sheetMap: Map<string, SheetInfo>; count: number; onChange: (s: StepSpec) => void; onMove: (d: number) => void; onRemove: () => void;
}) {
  const left = masterColumns(spec, sheetMap, i);
  const src = spec.sources.find((s) => s.alias === st.source);
  const right = src ? sourceColumns(src, sheetMap.get(src.sheet_id)) : [];
  const set = (p: Partial<StepSpec>) => onChange({ ...st, ...p });
  return (
    <div className="rounded-lg border border-slate-200 p-3">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="font-semibold w-6">{i + 1}.</span>
        <select className="input" value={st.type} onChange={(e) => set({ type: e.target.value as StepSpec["type"] })}><option value="join">Join</option><option value="append">Append rows of</option></select>
        <span className="font-mono text-blue-700">{st.source}</span>
        {st.type === "join" && <>
          <select className="input" value={st.how} onChange={(e) => set({ how: e.target.value as StepSpec["how"] })} title="Join type">
            <option value="left">Left: keep all master rows</option><option value="inner">Inner: matched only</option><option value="full">Full outer: keep everything</option>
            <option value="right">Right: keep all of {st.source}</option><option value="anti">Anti: master rows with no match</option><option value="semi">Semi: master rows with a match</option>
          </select>
          <select className="input" value={st.cardinality} onChange={(e) => set({ cardinality: e.target.value as StepSpec["cardinality"] })} title="Expected relationship">
            <option value="m:1">many-to-one</option><option value="1:1">one-to-one</option><option value="1:m">one-to-many</option><option value="m:m">many-to-many</option>
          </select>
          <select className="input" value={st.on_violation} onChange={(e) => set({ on_violation: e.target.value as StepSpec["on_violation"] })} title="If the data breaks the declared relationship">
            <option value="warn">warn on violation</option><option value="error">stop on violation</option>
          </select>
        </>}
        {st.type === "append" && <label className="flex items-center gap-1.5"><input type="checkbox" checked={st.add_source_column} onChange={(e) => set({ add_source_column: e.target.checked })} /> add Source_Name column</label>}
        <div className="ml-auto flex">
          <button className="btn-ghost px-1" disabled={i === 0} onClick={() => onMove(-1)}><ArrowUp size={14} /></button>
          <button className="btn-ghost px-1" disabled={i === count - 1} onClick={() => onMove(1)}><ArrowDown size={14} /></button>
          <button className="btn-danger px-1" onClick={onRemove}><Trash2 size={14} /></button>
        </div>
      </div>
      {st.type === "join" && (
        <div className="mt-2 pl-8 space-y-1.5">
          {(st.left_on.length ? st.left_on : [""]).map((l, k) => (
            <div key={k} className="flex items-center gap-2 text-sm">
              <span className="text-slate-500 w-14">{k === 0 ? "match" : "and"}</span>
              <select className="input w-64" value={l} onChange={(e) => { const lo = [...st.left_on]; lo[k] = e.target.value; const ro = [...st.right_on]; ro[k] ??= ""; set({ left_on: lo, right_on: ro }); }}>
                <option value="">master column…</option>{left.map((c) => <option key={c}>{c}</option>)}</select>
              <span>=</span>
              <select className="input w-64" value={st.right_on[k] ?? ""} onChange={(e) => { const ro = [...st.right_on]; ro[k] = e.target.value; const lo = [...st.left_on]; lo[k] ??= ""; set({ left_on: lo, right_on: ro }); }}>
                <option value="">{st.source} column…</option>{right.map((c) => <option key={c}>{c}</option>)}</select>
              {k > 0 && <button className="btn-ghost px-1" onClick={() => set({ left_on: st.left_on.filter((_, j) => j !== k), right_on: st.right_on.filter((_, j) => j !== k) })}><X size={13} /></button>}
            </div>
          ))}
          <div className="flex items-center gap-3 text-sm pl-16">
            <button className="text-xs text-accent" onClick={() => set({ left_on: [...st.left_on, ""], right_on: [...st.right_on, ""] })}><Plus size={12} className="inline" /> composite key</button>
            <select className="input" value={st.match_mode} onChange={(e) => set({ match_mode: e.target.value as StepSpec["match_mode"] })}>
              <option value="exact">Exact match</option><option value="case_insensitive">Case-insensitive, trimmed</option><option value="normalized">Normalized (ignore case, spaces, punctuation)</option>
            </select>
            <label className="flex items-center gap-1.5 text-xs"><input type="checkbox" checked={st.ignore_leading_zeros} onChange={(e) => set({ ignore_leading_zeros: e.target.checked })} /> ignore leading zeros</label>
          </div>
        </div>
      )}
    </div>
  );
}

// ======================================================================= output designer
function OutputColumns({ cols, setCols }: { cols: OutCol[]; setCols: (fn: (c: OutCol[]) => OutCol[]) => void }) {
  const drag = useRef<number | null>(null);
  const [over, setOver] = useState<number | null>(null);
  const move = (from: number, to: number) => setCols((c) => { const n = [...c]; const [m] = n.splice(from, 1); n.splice(to, 0, m); return n; });
  return (
    <div>
      <div className="flex items-center text-xs mb-1 gap-3">
        <span className="text-slate-500">{cols.filter((c) => c.include).length} of {cols.length} columns in output</span>
        <button className="text-accent ml-auto" onClick={() => setCols((c) => c.map((x) => ({ ...x, include: true })))}>Include all</button>
        <button className="text-accent" onClick={() => setCols((c) => c.map((x) => ({ ...x, include: false })))}>Exclude all</button>
      </div>
      <div className="border border-slate-200 rounded-lg max-h-[480px] overflow-auto divide-y divide-slate-100">
        {cols.map((c, i) => (
          <div key={c.source} draggable onDragStart={() => (drag.current = i)} onDragOver={(e) => { e.preventDefault(); setOver(i); }}
            onDragEnd={() => setOver(null)} onDrop={() => { if (drag.current != null && drag.current !== i) move(drag.current, i); drag.current = null; setOver(null); }}
            className={`flex items-center gap-2 px-2 py-1.5 text-sm bg-white ${over === i ? "border-t-2 border-t-blue-500" : ""} ${c.include ? "" : "opacity-50"}`}>
            <GripVertical size={14} className="text-slate-400 cursor-grab" />
            <span className="w-6 text-xs text-slate-400 tabular-nums">{i + 1}</span>
            <input type="checkbox" checked={c.include} onChange={() => setCols((x) => x.map((y, j) => j === i ? { ...y, include: !y.include } : y))} />
            <span className="w-56 truncate text-slate-500 text-xs" title={c.source}>{c.source}</span>
            <span className="text-slate-300">→</span>
            <input className="input py-0.5 flex-1" value={c.name} onChange={(e) => setCols((x) => x.map((y, j) => j === i ? { ...y, name: e.target.value } : y))} />
          </div>
        ))}
      </div>
    </div>
  );
}

function OutputSettings({ spec, cols, update }: { spec: Spec; cols: OutCol[]; update: (fn: (s: Spec) => Spec) => void }) {
  const o = spec.output;
  const set = (p: Partial<Spec["output"]>) => update((s) => { s.output = { ...s.output, ...p }; return s; });
  return (
    <div className="space-y-3 text-sm">
      <label className="block"><div className="label mb-1">Format</div>
        <select className="input w-full" value={o.format} onChange={(e) => set({ format: e.target.value as any })}>
          <option value="xlsx">Excel workbook (.xlsx) + exception sheets</option><option value="csv">CSV (no row limit) + exception workbook</option><option value="parquet">Parquet (no row limit) + exception workbook</option>
        </select></label>
      <label className="block"><div className="label mb-1">File name pattern</div>
        <input className="input w-full font-mono text-xs" value={o.file_name_pattern} onChange={(e) => set({ file_name_pattern: e.target.value })} />
        <div className="text-xs text-slate-500 mt-1">Tokens: YYYYMMDD, HHMM, HHMMSS, {"{TEMPLATE}"} (IST)</div></label>
      <div><div className="label mb-1">Sort by</div>
        <MultiPick options={cols.map((c) => c.source)} value={o.sort} onChange={(v) => set({ sort: v })} placeholder="No sorting (source order)" />
        <label className="flex items-center gap-1.5 mt-1 text-xs"><input type="checkbox" checked={o.sort_descending} onChange={(e) => set({ sort_descending: e.target.checked })} /> descending</label></div>
      <DedupeEditor title="Master-level duplicates" cols={cols.map((c) => c.source)} value={spec.dedupe ?? null} onChange={(d) => update((s) => { s.dedupe = d; return s; })} />
      <label className="flex items-center gap-1.5"><input type="checkbox" checked={o.include_exception_sheets} onChange={(e) => set({ include_exception_sheets: e.target.checked })} /> Include unmatched / duplicate sheets</label>
      <label className="flex items-center gap-1.5"><input type="checkbox" checked={o.include_lineage} onChange={(e) => set({ include_lineage: e.target.checked })} /> Add source row-number columns (lineage)</label>
      <div className="text-xs text-slate-500 rounded-lg bg-slate-50 p-2">Excel sheets hold at most 1,048,576 rows. Larger masters are split across Master, Master_2 … sheets; nothing is truncated. Use CSV/Parquet for very large outputs.</div>
    </div>
  );
}
