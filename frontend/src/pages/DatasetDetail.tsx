import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Download, GitCompare, History, KeyRound, LayoutDashboard, RotateCcw, Trash2, UploadCloud } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Badge, Button, Card, ErrorBox, Modal, QualityPill, Select, Spinner, Tabs, cn, useToast } from "../components/ui";
import { api, download } from "../lib/api";
import { useAuth } from "../lib/auth";
import { fmtCell, fmtDate, timeAgo } from "../lib/format";
import type { ChangeSummary, Dashboard, Dataset, DatasetVersion, QueryResult } from "../lib/types";
import { DataTable } from "../widgets/WidgetView";
import { ChangeSummaryView, TYPE_TONE, UploadWizard } from "./UploadWizard";

type Tab = "data" | "columns" | "quality" | "history";
const SEMANTICS = ["date", "currency", "numeric", "categorical", "text", "boolean", "identifier"];

export default function DatasetDetail() {
  const { id } = useParams();
  const { can } = useAuth();
  const nav = useNavigate();
  const qc = useQueryClient();
  const toast = useToast();
  const [tab, setTab] = useState<Tab>("data");
  const [upload, setUpload] = useState(false);
  const q = useQuery({ queryKey: ["dataset", id], queryFn: () => api<Dataset>(`/api/datasets/${id}`) });
  const gen = useMutation({ mutationFn: () => api<Dashboard>("/api/dashboards/generate", { body: { dataset_id: id } }), onSuccess: (d) => nav(`/dashboards/${d.id}`) });
  const del = useMutation({
    mutationFn: () => api(`/api/datasets/${id}`, { method: "DELETE" }),
    onSuccess: () => { qc.invalidateQueries(); toast("Dataset deleted"); nav("/workspace"); },
  });
  if (q.isLoading) return <Spinner />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = q.data!;
  return (
    <>
      <Link to="/workspace" className="mb-3 inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800"><ArrowLeft className="size-4" /> Data workspace</Link>
      <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-navy-900">{d.name}</h1>
          <div className="mt-1 flex flex-wrap items-center gap-2 text-sm text-slate-500">
            <span>{d.row_count.toLocaleString()} rows · {d.column_count} columns</span>
            <Badge tone="blue">version {d.current_version}</Badge>
            <QualityPill score={d.quality_score} />
            <span title={fmtDate(d.last_synced_at, true)}>Updated {timeAgo(d.last_synced_at)}</span>
            {d.primary_key.length > 0 && <span className="inline-flex items-center gap-1"><KeyRound className="size-3.5" />{d.primary_key.join(", ")}</span>}
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {can("datasets.upload") && <Button onClick={() => setUpload(true)} icon={<UploadCloud className="size-4" />}>Upload new version</Button>}
          {can("dashboards.edit") && <Button variant="secondary" loading={gen.isPending} onClick={() => gen.mutate()} icon={<LayoutDashboard className="size-4" />}>Build dashboard</Button>}
          {can("exports.run") && (
            <>
              <Button variant="secondary" onClick={() => download(`/api/datasets/${id}/export?format=xlsx`)} icon={<Download className="size-4" />}>Excel</Button>
              <Button variant="secondary" onClick={() => download(`/api/datasets/${id}/export?format=csv`)} icon={<Download className="size-4" />}>CSV</Button>
            </>
          )}
          {can("datasets.delete") && <Button variant="ghost" onClick={() => window.confirm(`Delete ${d.name} and all ${d.current_version} versions? Dashboards using it will show an error.`) && del.mutate()} icon={<Trash2 className="size-4 text-red-600" />} />}
        </div>
      </div>
      <Tabs<Tab> value={tab} onChange={setTab} tabs={[{ key: "data", label: "Data" }, { key: "columns", label: "Columns & types" }, { key: "quality", label: "Data quality" }, { key: "history", label: `Version history (${d.current_version})` }]} />
      <div className="mt-4">
        {tab === "data" && <RowsTab d={d} />}
        {tab === "columns" && <ColumnsTab d={d} />}
        {tab === "quality" && <QualityTab d={d} />}
        {tab === "history" && <HistoryTab d={d} />}
      </div>
      <UploadWizard open={upload} onClose={() => setUpload(false)} targetDataset={d.id} />
    </>
  );
}

function RowsTab({ d }: { d: Dataset }) {
  const [version, setVersion] = useState<number>(d.current_version);
  const [offset, setOffset] = useState(0);
  const limit = 100;
  const q = useQuery({ queryKey: ["rows", d.id, version, offset], queryFn: () => api<QueryResult>(`/api/datasets/${d.id}/rows?version=${version}&offset=${offset}&limit=${limit}`) });
  return (
    <Card>
      <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 px-4 py-2.5 text-sm">
        <span className="text-slate-500">Version</span>
        <Select className="h-8 w-28" value={version} onChange={(e) => { setVersion(Number(e.target.value)); setOffset(0); }}>
          {Array.from({ length: d.current_version }, (_, i) => d.current_version - i).map((v) => <option key={v} value={v}>v{v}{v === d.current_version ? " (current)" : ""}</option>)}
        </Select>
        {q.data && <span className="ml-auto text-xs text-slate-500">Rows {offset + 1}–{offset + q.data.rows.length} of {q.data.total_rows?.toLocaleString()}</span>}
        <Button size="sm" variant="secondary" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - limit))}>Previous</Button>
        <Button size="sm" variant="secondary" disabled={!q.data || offset + limit >= (q.data.total_rows || 0)} onClick={() => setOffset(offset + limit)}>Next</Button>
      </div>
      <div className="h-[60vh]">{q.isLoading ? <Spinner /> : q.error ? <div className="p-4"><ErrorBox error={q.error} /></div> : <DataTable res={q.data!} compact />}</div>
    </Card>
  );
}

function ColumnsTab({ d }: { d: Dataset }) {
  const { can } = useAuth();
  const qc = useQueryClient();
  const toast = useToast();
  const patch = useMutation({
    mutationFn: (body: object) => api(`/api/datasets/${d.id}`, { method: "PATCH", body }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["dataset", d.id] }); qc.invalidateQueries({ queryKey: ["datasets"] }); toast("Saved"); },
    onError: (e) => toast((e as Error).message, "error"),
  });
  return (
    <Card className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="border-b border-slate-200 text-left text-xs text-slate-500">
          <tr>
            <th className="px-4 py-2.5 font-medium">Column</th>
            <th className="px-4 py-2.5 font-medium">Storage type</th>
            <th className="px-4 py-2.5 font-medium">Business type</th>
            <th className="px-4 py-2.5 font-medium">Profile</th>
            <th className="px-4 py-2.5 font-medium">Key</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {d.columns.map((c) => {
            const s = c.stats || {};
            return (
              <tr key={c.name}>
                <td className="px-4 py-2 font-medium text-navy-900">{c.name}</td>
                <td className="px-4 py-2 text-slate-500">{c.data_type}</td>
                <td className="px-4 py-2">
                  {can("datasets.upload") ? (
                    <Select className="h-8 w-36 text-xs" value={c.semantic_type} onChange={(e) => patch.mutate({ column_types: { [c.name]: e.target.value } })}>
                      {SEMANTICS.map((x) => <option key={x}>{x}</option>)}
                    </Select>
                  ) : <Badge tone={TYPE_TONE[c.semantic_type]}>{c.semantic_type}</Badge>}
                </td>
                <td className="px-4 py-2 text-xs text-slate-500">
                  {String(s.distinct ?? "–")} distinct · {String(s.non_null ?? "–")} filled
                  {s.min !== undefined && <> · {fmtCell(s.min, c.data_type)} → {fmtCell(s.max, c.data_type)}</>}
                  {Array.isArray(s.top_values) && <> · top: {(s.top_values as { value: string }[]).slice(0, 3).map((t) => t.value).join(", ")}</>}
                </td>
                <td className="px-4 py-2">
                  <input
                    type="checkbox"
                    className="accent-brand-600"
                    disabled={!can("datasets.upload")}
                    checked={d.primary_key.includes(c.name)}
                    onChange={(e) => patch.mutate({ primary_key: e.target.checked ? [...d.primary_key, c.name] : d.primary_key.filter((k) => k !== c.name) })}
                  />
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </Card>
  );
}

function QualityTab({ d }: { d: Dataset }) {
  const qd = d.quality;
  if (!qd) return <p className="text-sm text-slate-500">No quality results yet.</p>;
  const bars = [
    { label: "Completeness", v: qd.completeness, hint: `${qd.missing_cells.toLocaleString()} missing cells` },
    { label: "Validity", v: qd.validity, hint: `${qd.invalid_cells.toLocaleString()} invalid cells` },
    { label: "Uniqueness", v: qd.uniqueness, hint: `${qd.duplicate_rows.toLocaleString()} duplicate rows` },
  ];
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <Card className="p-5">
        <div className="text-xs font-medium text-slate-500">Overall quality score</div>
        <div className="mt-1 text-4xl font-semibold text-navy-900">{qd.score}%</div>
        <div className="mt-4 space-y-3">
          {bars.map((b) => (
            <div key={b.label}>
              <div className="flex justify-between text-xs"><span className="font-medium text-slate-700">{b.label}</span><span className="text-slate-500">{b.v}%</span></div>
              <div className="mt-1 h-2 overflow-hidden rounded-full bg-slate-100"><div className={cn("h-full rounded-full", b.v >= 95 ? "bg-emerald-500" : b.v >= 80 ? "bg-amber-500" : "bg-red-500")} style={{ width: `${b.v}%` }} /></div>
              <div className="mt-0.5 text-[11px] text-slate-400">{b.hint}</div>
            </div>
          ))}
        </div>
      </Card>
      <Card className="lg:col-span-2">
        <div className="border-b border-slate-100 px-4 py-3 font-semibold text-navy-900">Issues ({qd.issues.length})</div>
        {qd.issues.length === 0 ? <p className="p-4 text-sm text-emerald-700">No issues found. Clean data!</p> : (
          <ul className="divide-y divide-slate-100">
            {qd.issues.map((i, k) => (
              <li key={k} className="flex items-center gap-3 px-4 py-2.5 text-sm">
                <Badge tone={i.severity === "error" ? "red" : "amber"}>{i.severity}</Badge>
                <span className="flex-1 text-slate-700">{i.message}</span>
                <span className="text-xs text-slate-400">{i.type.replace("_", " ")}</span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

function HistoryTab({ d }: { d: Dataset }) {
  const { can } = useAuth();
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["versions", d.id], queryFn: () => api<DatasetVersion[]>(`/api/datasets/${d.id}/versions`) });
  const [open, setOpen] = useState<DatasetVersion | null>(null);
  const [cmp, setCmp] = useState<{ base: number; target: number }>({ base: Math.max(1, d.current_version - 1), target: d.current_version });
  const [showCmp, setShowCmp] = useState(false);
  const compare = useQuery({ queryKey: ["compare", d.id, cmp], queryFn: () => api<ChangeSummary & { columns_added: string[]; columns_removed: string[] }>(`/api/datasets/${d.id}/compare?base=${cmp.base}&target=${cmp.target}`), enabled: showCmp });
  const restore = useMutation({
    mutationFn: (v: number) => api(`/api/datasets/${d.id}/versions/${v}/restore`, { method: "POST" }),
    onSuccess: () => { qc.invalidateQueries(); toast("Version restored as a new version"); },
    onError: (e) => toast((e as Error).message, "error"),
  });
  if (q.isLoading) return <Spinner />;
  const versions = q.data || [];
  return (
    <div className="grid gap-4 lg:grid-cols-[1fr_340px]">
      <Card>
        <div className="flex items-center gap-2 border-b border-slate-100 px-4 py-3 font-semibold text-navy-900"><History className="size-4" /> Data-change timeline</div>
        <ol className="relative px-4 py-3">
          {versions.map((v, i) => {
            const s = v.change_summary;
            return (
              <li key={v.id} className="relative flex gap-3 pb-5 last:pb-0">
                {i < versions.length - 1 && <span className="absolute left-[11px] top-6 h-full w-px bg-slate-200" />}
                <span className={cn("z-10 mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-full text-[10px] font-bold", v.version === d.current_version ? "bg-brand-600 text-white" : "bg-slate-200 text-slate-600")}>{v.version}</span>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-medium text-navy-900">{v.mode === "create" ? "Created" : v.mode === "restore" ? `Restored v${s.restored_from}` : `${v.mode[0].toUpperCase()}${v.mode.slice(1)}d`}</span>
                    {v.source_filename && <span className="truncate text-xs text-slate-500">from {v.source_filename}</span>}
                    {v.version === d.current_version && <Badge tone="blue">current</Badge>}
                  </div>
                  <div className="mt-0.5 text-xs text-slate-500">{fmtDate(v.created_at, true)} · {v.created_by || "system"} · {v.row_count.toLocaleString()} rows</div>
                  <div className="mt-1.5 flex flex-wrap gap-1.5 text-[11px]">
                    <Badge tone="green">+{s.added} new</Badge>
                    {s.updated > 0 && <Badge tone="blue">{s.updated} updated</Badge>}
                    {s.removed > 0 && <Badge tone="red">{s.removed} removed</Badge>}
                    {(s.duplicates_in_file || 0) + (s.duplicates_skipped || 0) > 0 && <Badge tone="amber">{(s.duplicates_in_file || 0) + (s.duplicates_skipped || 0)} duplicates</Badge>}
                    {!!s.validation_failures && <Badge tone="red">{s.validation_failures} validation failures</Badge>}
                    {v.quality_score !== null && <QualityPill score={v.quality_score} />}
                  </div>
                  <div className="mt-1.5 flex gap-3 text-xs">
                    <button className="font-medium text-brand-600 hover:underline" onClick={() => setOpen(v)}>Details</button>
                    {can("exports.run") && <button className="text-slate-500 hover:underline" onClick={() => download(`/api/datasets/${d.id}/export?format=xlsx&version=${v.version}`)}>Download</button>}
                    {can("datasets.upload") && v.version !== d.current_version && (
                      <button className="inline-flex items-center gap-1 text-slate-500 hover:underline" onClick={() => window.confirm(`Restore version ${v.version}? This creates version ${d.current_version + 1}; nothing is deleted.`) && restore.mutate(v.version)}>
                        <RotateCcw className="size-3" /> Restore
                      </button>
                    )}
                  </div>
                </div>
              </li>
            );
          })}
        </ol>
      </Card>
      <Card className="h-fit p-4">
        <div className="mb-3 flex items-center gap-2 font-semibold text-navy-900"><GitCompare className="size-4" /> Compare snapshots</div>
        <div className="flex items-center gap-2">
          <Select value={cmp.base} onChange={(e) => setCmp({ ...cmp, base: Number(e.target.value) })}>{versions.map((v) => <option key={v.version} value={v.version}>v{v.version}</option>)}</Select>
          <span className="text-slate-400">→</span>
          <Select value={cmp.target} onChange={(e) => setCmp({ ...cmp, target: Number(e.target.value) })}>{versions.map((v) => <option key={v.version} value={v.version}>v{v.version}</option>)}</Select>
        </div>
        <Button className="mt-3 w-full" variant="secondary" disabled={versions.length < 2} onClick={() => setShowCmp(true)}>Compare</Button>
        {showCmp && compare.isLoading && <Spinner />}
        {showCmp && compare.data && (
          <div className="mt-3 space-y-1 text-sm">
            <div className="flex justify-between"><span className="text-slate-500">Rows</span><span>{compare.data.rows_before.toLocaleString()} → {compare.data.rows_after.toLocaleString()}</span></div>
            <div className="flex justify-between"><span className="text-slate-500">Added</span><span className="text-emerald-700">+{compare.data.added.toLocaleString()}</span></div>
            <div className="flex justify-between"><span className="text-slate-500">Changed</span><span className="text-brand-700">{compare.data.updated.toLocaleString()}</span></div>
            <div className="flex justify-between"><span className="text-slate-500">Removed</span><span className="text-red-700">{compare.data.removed.toLocaleString()}</span></div>
            {compare.data.columns_added.length > 0 && <div className="text-xs text-slate-500">New columns: {compare.data.columns_added.join(", ")}</div>}
          </div>
        )}
      </Card>
      <Modal open={!!open} onClose={() => setOpen(null)} title={`Version ${open?.version} change summary`} wide>
        {open && <ChangeSummaryView s={open.change_summary} />}
      </Modal>
    </div>
  );
}
