import { useMutation, useQuery } from "@tanstack/react-query";
import { Activity, ArrowRight, Database, FileSpreadsheet, LayoutDashboard, Plus, ShieldCheck, Sparkles, Table2, UploadCloud } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Badge, Button, Card, Empty, Modal, PageHeader, QualityPill, Select, Spinner, Stat, Field, Input } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { fmtDate, timeAgo } from "../lib/format";
import type { Dashboard, Dataset } from "../lib/types";
import { WidgetView } from "../widgets/WidgetView";
import { UploadWizard } from "./UploadWizard";

type OverviewData = {
  data_sources: number; datasets: number; dashboards: number; total_rows: number; data_quality_score: number | null; last_sync_at: string | null;
  processing: { succeeded: number; failed: number; running: number };
  recent_updates: { dataset_id: string; dataset_name: string; version: number; mode: string; source_filename: string; created_at: string; by: string; added: number; updated: number; removed: number; duplicates: number }[];
};

export default function OverviewPage() {
  const { user, can } = useAuth();
  const [upload, setUpload] = useState(false);
  const [create, setCreate] = useState(false);
  const q = useQuery({ queryKey: ["overview"], queryFn: () => api<OverviewData>("/api/overview") });
  const datasets = useQuery({ queryKey: ["datasets"], queryFn: () => api<Dataset[]>("/api/datasets") });
  if (q.isLoading) return <Spinner />;
  const d = q.data!;
  const first = datasets.data?.[0];
  const money = first?.columns.filter((c) => c.semantic_type === "currency").slice(0, 3) || [];
  return (
    <>
      <PageHeader
        title={`Good ${new Date().getHours() < 12 ? "morning" : new Date().getHours() < 17 ? "afternoon" : "evening"}, ${user?.full_name.split(" ")[0] || ""}`}
        subtitle={`${user?.organization.name} · Here's the state of your data today.`}
        actions={
          <>
            {can("datasets.upload") && (
              <Button variant="secondary" onClick={() => setUpload(true)} icon={<UploadCloud className="size-4" />}>
                Upload data
              </Button>
            )}
            {can("dashboards.edit") && (
              <Button onClick={() => setCreate(true)} icon={<Plus className="size-4" />}>
                Create Dashboard
              </Button>
            )}
          </>
        }
      />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <Stat label="Connected data sources" value={d.data_sources} icon={<Database className="size-4" />} />
        <Stat label="Datasets" value={d.datasets} sub={`${d.total_rows.toLocaleString()} rows`} icon={<Table2 className="size-4" />} />
        <Stat label="Dashboards" value={d.dashboards} icon={<LayoutDashboard className="size-4" />} />
        <Stat label="Data quality score" value={d.data_quality_score !== null ? `${d.data_quality_score}%` : "–"} sub="average across datasets" icon={<ShieldCheck className="size-4" />} />
        <Stat label="Latest synchronisation" value={<span className="text-lg">{timeAgo(d.last_sync_at)}</span>} sub={fmtDate(d.last_sync_at, true)} icon={<Activity className="size-4" />} />
        <Stat
          label="Data processing"
          value={<span className="text-lg">{d.processing.running ? `${d.processing.running} running` : "Idle"}</span>}
          sub={<>{d.processing.succeeded} succeeded · <span className={d.processing.failed ? "text-red-600" : ""}>{d.processing.failed} failed</span></>}
          icon={<Sparkles className="size-4" />}
        />
      </div>

      {d.datasets === 0 ? (
        <div className="mt-6">
          <Empty
            icon={<FileSpreadsheet className="size-6" />}
            title="Start by uploading your first spreadsheet"
            text="Upload an Excel or CSV file. NOVARQ detects sheets, headers, data types and quality issues, then you can build a dashboard in one click. Sample files are in the sample_data folder of the repository."
            action={can("datasets.upload") && <Button onClick={() => setUpload(true)} icon={<UploadCloud className="size-4" />}>Upload data</Button>}
          />
        </div>
      ) : (
        <div className="mt-6 grid gap-4 lg:grid-cols-3">
          <Card className="lg:col-span-2">
            <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
              <h3 className="font-semibold text-navy-900">Important business KPIs</h3>
              {first && <span className="text-xs text-slate-500">from {first.name}</span>}
            </div>
            <div className="grid gap-3 p-4 sm:grid-cols-3">
              {(money.length ? money : []).map((c) => (
                <div key={c.name} className="h-24 rounded-lg bg-slate-50 p-3">
                  <div className="mb-1 text-xs text-slate-500">Total {c.name}</div>
                  <WidgetView
                    widget={{ id: c.name, page_index: 0, widget_type: "kpi", title: "", description: "", config: { dataset_id: first!.id, measures: [{ column: c.name, agg: "sum" }] }, layout: { x: 0, y: 0, w: 1, h: 1 } }}
                    runtime={{ filters: [] }}
                  />
                </div>
              ))}
              {first && (
                <div className="h-24 rounded-lg bg-slate-50 p-3">
                  <div className="mb-1 text-xs text-slate-500">Records in {first.name}</div>
                  <div className="text-2xl font-semibold text-navy-900">{first.row_count.toLocaleString()}</div>
                </div>
              )}
            </div>
            {first?.columns.some((c) => c.data_type === "date") && money[0] && (
              <div className="h-64 px-4 pb-4">
                <WidgetView
                  widget={{ id: "trend", page_index: 0, widget_type: "area", title: "", description: "", layout: { x: 0, y: 0, w: 1, h: 1 },
                    config: { dataset_id: first.id, dimensions: [{ column: first.columns.find((c) => c.data_type === "date")!.name, grain: "month" }], measures: [{ column: money[0].name, agg: "sum" }] } }}
                  runtime={{ filters: [] }}
                />
              </div>
            )}
          </Card>
          <Card>
            <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
              <h3 className="font-semibold text-navy-900">Recent data updates</h3>
              <Link to="/automation" className="text-xs font-medium text-brand-600 hover:underline">All logs</Link>
            </div>
            <ul className="divide-y divide-slate-100">
              {d.recent_updates.map((u, i) => (
                <li key={i} className="px-4 py-2.5">
                  <Link to={`/workspace/${u.dataset_id}`} className="flex items-center justify-between gap-2">
                    <span className="truncate text-sm font-medium text-navy-900">{u.dataset_name}</span>
                    <Badge tone="blue">v{u.version} · {u.mode}</Badge>
                  </Link>
                  <div className="mt-0.5 text-xs text-slate-500">
                    {timeAgo(u.created_at)} by {u.by || "system"} · <span className="text-emerald-700">+{u.added}</span> · <span className="text-brand-700">~{u.updated}</span>
                    {u.removed ? <span className="text-red-600"> · −{u.removed}</span> : null}
                    {u.duplicates ? <span className="text-amber-700"> · {u.duplicates} dup</span> : null}
                  </div>
                </li>
              ))}
            </ul>
          </Card>
        </div>
      )}
      {datasets.data && datasets.data.length > 0 && (
        <Card className="mt-4">
          <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
            <h3 className="font-semibold text-navy-900">Datasets</h3>
            <Link to="/workspace" className="flex items-center gap-1 text-xs font-medium text-brand-600 hover:underline">Data workspace <ArrowRight className="size-3" /></Link>
          </div>
          <div className="divide-y divide-slate-100">
            {datasets.data.slice(0, 6).map((ds) => (
              <Link key={ds.id} to={`/workspace/${ds.id}`} className="flex items-center gap-3 px-4 py-2.5 hover:bg-slate-50">
                <Table2 className="size-4 text-slate-400" />
                <span className="flex-1 truncate text-sm font-medium">{ds.name}</span>
                <span className="hidden text-xs text-slate-500 sm:inline">{ds.row_count.toLocaleString()} rows · v{ds.current_version}</span>
                <QualityPill score={ds.quality_score} />
              </Link>
            ))}
          </div>
        </Card>
      )}
      <UploadWizard open={upload} onClose={() => setUpload(false)} />
      <CreateDashboardModal open={create} onClose={() => setCreate(false)} />
    </>
  );
}

export function CreateDashboardModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const nav = useNavigate();
  const datasets = useQuery({ queryKey: ["datasets"], queryFn: () => api<Dataset[]>("/api/datasets"), enabled: open });
  const [name, setName] = useState("");
  const [dept, setDept] = useState("General");
  const [ds, setDs] = useState("");
  const m = useMutation({
    mutationFn: () =>
      ds
        ? api<Dashboard>("/api/dashboards/generate", { body: { dataset_id: ds, name: name || undefined, department: dept } })
        : api<Dashboard>("/api/dashboards", { body: { name: name || "Untitled dashboard", department: dept, pages: ["Page 1"], widgets: [] } }),
    onSuccess: (d) => {
      onClose();
      nav(`/dashboards/${d.id}`);
    },
  });
  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Create dashboard"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button loading={m.isPending} onClick={() => m.mutate()}>{ds ? "Generate dashboard" : "Start from blank"}</Button>
        </>
      }
    >
      <div className="space-y-4">
        <Field label="Name">
          <Input autoFocus placeholder="e.g. Sales performance" value={name} onChange={(e) => setName(e.target.value)} />
        </Field>
        <Field label="Department">
          <Select value={dept} onChange={(e) => setDept(e.target.value)}>
            {["General", "CEO", "Finance", "Sales", "Operations", "HR", "Marketing", "Procurement", "Inventory"].map((d) => (
              <option key={d}>{d}</option>
            ))}
          </Select>
        </Field>
        <Field label="Start from" hint="Pick a dataset to auto-build KPI cards, trends and breakdowns you can then edit, or leave blank to design from scratch.">
          <Select value={ds} onChange={(e) => setDs(e.target.value)}>
            <option value="">Blank canvas</option>
            {datasets.data?.map((d) => (
              <option key={d.id} value={d.id}>
                Auto-build from {d.name}
              </option>
            ))}
          </Select>
        </Field>
        {m.error && <p className="text-sm text-red-600">{(m.error as Error).message}</p>}
      </div>
    </Modal>
  );
}
