import { useQuery } from "@tanstack/react-query";
import { Boxes, CheckCircle2, Clock, Database, FileSpreadsheet, Search, Table2, UploadCloud, XCircle } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Badge, Button, Card, Empty, Input, PageHeader, QualityPill, Spinner } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { fmtDate, timeAgo } from "../lib/format";
import type { Dataset } from "../lib/types";
import { UploadWizard } from "./UploadWizard";

type Source = { id: string; name: string; connector_key: string; connector_name: string; status: string; last_sync_at: string | null; created_at: string; dataset_count: number };
type ConnectorT = { key: string; name: string; category: string; auth_type: string; status: string; phase: number; description: string; configured: number };
type Job = { id: string; dataset_id: string; dataset_name: string; trigger: string; status: string; attempts: number; started_at: string; finished_at: string; error: string | null; log: { at: string; message: string }[] };

export function DataSourcesPage() {
  const { can } = useAuth();
  const [upload, setUpload] = useState(false);
  const q = useQuery({ queryKey: ["data-sources"], queryFn: () => api<Source[]>("/api/data-sources") });
  return (
    <>
      <PageHeader
        title="Data Sources"
        subtitle="Every file and system feeding your analytics, with freshness at a glance."
        actions={
          <>
            <Link to="/marketplace"><Button variant="secondary" icon={<Boxes className="size-4" />}>Browse connectors</Button></Link>
            {can("datasets.upload") && <Button onClick={() => setUpload(true)} icon={<UploadCloud className="size-4" />}>Upload files</Button>}
          </>
        }
      />
      {q.isLoading ? <Spinner /> : !q.data?.length ? (
        <Empty icon={<Database className="size-6" />} title="No data sources yet" text="Upload Excel or CSV files to get started. Database, API and ERP connectors arrive in the next phases." action={can("datasets.upload") && <Button onClick={() => setUpload(true)}>Upload files</Button>} />
      ) : (
        <Card>
          <table className="w-full text-sm">
            <thead className="border-b border-slate-200 text-left text-xs text-slate-500">
              <tr>
                <th className="px-4 py-2.5 font-medium">Source</th>
                <th className="hidden px-4 py-2.5 font-medium sm:table-cell">Connector</th>
                <th className="px-4 py-2.5 font-medium">Datasets</th>
                <th className="hidden px-4 py-2.5 font-medium md:table-cell">Last sync</th>
                <th className="px-4 py-2.5 font-medium">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {q.data.map((s) => (
                <tr key={s.id}>
                  <td className="px-4 py-2.5"><div className="flex items-center gap-2 font-medium text-navy-900"><FileSpreadsheet className="size-4 text-emerald-600" />{s.name}</div></td>
                  <td className="hidden px-4 py-2.5 text-slate-600 sm:table-cell">{s.connector_name}</td>
                  <td className="px-4 py-2.5">{s.dataset_count}</td>
                  <td className="hidden px-4 py-2.5 text-slate-500 md:table-cell" title={fmtDate(s.last_sync_at, true)}>{timeAgo(s.last_sync_at)}</td>
                  <td className="px-4 py-2.5"><Badge tone={s.status === "active" ? "green" : "amber"}>{s.status}</Badge></td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
      <UploadWizard open={upload} onClose={() => setUpload(false)} />
    </>
  );
}

export function MarketplacePage() {
  const q = useQuery({ queryKey: ["connectors"], queryFn: () => api<ConnectorT[]>("/api/connectors") });
  const [search, setSearch] = useState("");
  const list = (q.data || []).filter((c) => !search || `${c.name} ${c.category}`.toLowerCase().includes(search.toLowerCase()));
  const cats = [...new Set(list.map((c) => c.category))];
  return (
    <>
      <PageHeader
        title="Integration Marketplace"
        subtitle="Add, configure and manage integrations. File upload is live; other connectors are listed with the phase they ship in."
        actions={<div className="relative"><Search className="absolute left-2.5 top-2.5 size-4 text-slate-400" /><Input className="w-64 pl-8" placeholder="Search connectors" value={search} onChange={(e) => setSearch(e.target.value)} /></div>}
      />
      {q.isLoading ? <Spinner /> : cats.map((cat) => (
        <div key={cat} className="mb-6">
          <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">{cat}</h3>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {list.filter((c) => c.category === cat).map((c) => (
              <Card key={c.key} className="flex flex-col p-4">
                <div className="flex items-start justify-between gap-2">
                  <div className="flex size-9 items-center justify-center rounded-lg bg-navy-900 text-sm font-bold text-white">{c.name.slice(0, 2).toUpperCase()}</div>
                  {c.status === "available" ? <Badge tone="green">Available</Badge> : <Badge>Phase {c.phase}</Badge>}
                </div>
                <div className="mt-3 font-semibold text-navy-900">{c.name}</div>
                <div className="mt-0.5 flex-1 text-xs text-slate-500">{c.description || `${c.category} connector`}</div>
                <div className="mt-3 flex items-center justify-between text-[11px] text-slate-400">
                  <span>Auth: {c.auth_type.replace("_", " ")}</span>
                  {c.configured > 0 && <span className="text-emerald-700">{c.configured} configured</span>}
                </div>
              </Card>
            ))}
          </div>
        </div>
      ))}
    </>
  );
}

export function WorkspacePage() {
  const { can } = useAuth();
  const [upload, setUpload] = useState(false);
  const [search, setSearch] = useState("");
  const q = useQuery({ queryKey: ["datasets"], queryFn: () => api<Dataset[]>("/api/datasets") });
  const list = (q.data || []).filter((d) => !search || d.name.toLowerCase().includes(search.toLowerCase()));
  return (
    <>
      <PageHeader
        title="Data Workspace"
        subtitle="Explore datasets, inspect quality, compare versions and track every change."
        actions={
          <>
            <div className="relative"><Search className="absolute left-2.5 top-2.5 size-4 text-slate-400" /><Input className="w-56 pl-8" placeholder="Search datasets" value={search} onChange={(e) => setSearch(e.target.value)} /></div>
            {can("datasets.upload") && <Button onClick={() => setUpload(true)} icon={<UploadCloud className="size-4" />}>Upload</Button>}
          </>
        }
      />
      {q.isLoading ? <Spinner /> : !list.length ? (
        <Empty icon={<Table2 className="size-6" />} title="No datasets" text="Upload a spreadsheet to create your first dataset." action={can("datasets.upload") && <Button onClick={() => setUpload(true)}>Upload data</Button>} />
      ) : (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {list.map((d) => (
            <Link key={d.id} to={`/workspace/${d.id}`}>
              <Card className="h-full p-4 transition hover:border-brand-300 hover:shadow-md">
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2 font-semibold text-navy-900"><Table2 className="size-4 text-brand-600" />{d.name}</div>
                  <QualityPill score={d.quality_score} />
                </div>
                <div className="mt-2 text-xs text-slate-500">
                  {d.row_count.toLocaleString()} rows · {d.column_count} columns · version {d.current_version}
                  {d.primary_key.length > 0 && <> · key: {d.primary_key.join(", ")}</>}
                </div>
                <div className="mt-3 flex flex-wrap gap-1">
                  {d.columns.slice(0, 6).map((c) => <Badge key={c.name}>{c.name}</Badge>)}
                  {d.columns.length > 6 && <Badge>+{d.columns.length - 6}</Badge>}
                </div>
                <div className="mt-3 text-[11px] text-slate-400">Synced {timeAgo(d.last_synced_at)}</div>
              </Card>
            </Link>
          ))}
        </div>
      )}
      <UploadWizard open={upload} onClose={() => setUpload(false)} />
    </>
  );
}

export function AutomationPage() {
  const q = useQuery({ queryKey: ["jobs"], queryFn: () => api<Job[]>("/api/jobs?limit=100"), refetchInterval: 15000 });
  return (
    <>
      <PageHeader title="Automation" subtitle="Synchronisation logs for every data refresh. Scheduled refresh, retries and failure notifications for connectors arrive in Phase 2." />
      {q.isLoading ? <Spinner /> : !q.data?.length ? (
        <Empty icon={<Clock className="size-6" />} title="No synchronisation runs yet" text="Each upload creates a sync log entry here." />
      ) : (
        <Card>
          <ul className="divide-y divide-slate-100">
            {q.data.map((j) => (
              <li key={j.id} className="flex items-start gap-3 px-4 py-3">
                {j.status === "succeeded" ? <CheckCircle2 className="mt-0.5 size-4 text-emerald-600" /> : j.status === "failed" ? <XCircle className="mt-0.5 size-4 text-red-600" /> : <Clock className="mt-0.5 size-4 text-amber-500" />}
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <Link to={`/workspace/${j.dataset_id}`} className="font-medium text-navy-900 hover:text-brand-700">{j.dataset_name || "Deleted dataset"}</Link>
                    <Badge>{j.trigger}</Badge>
                    <Badge tone={j.status === "succeeded" ? "green" : j.status === "failed" ? "red" : "amber"}>{j.status}</Badge>
                  </div>
                  <div className="mt-0.5 text-xs text-slate-500">{j.log?.[0]?.message || j.error}</div>
                </div>
                <div className="text-right text-xs text-slate-400">{fmtDate(j.finished_at || j.started_at, true)}</div>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </>
  );
}
