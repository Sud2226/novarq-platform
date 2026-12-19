import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, FileSpreadsheet, FileText, LayoutDashboard, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Badge, Button, Card, Empty, PageHeader, Select, Spinner, useToast } from "../components/ui";
import { api, download } from "../lib/api";
import { useAuth } from "../lib/auth";
import { timeAgo } from "../lib/format";
import type { Dashboard } from "../lib/types";
import { CreateDashboardModal } from "./Overview";

export default function DashboardsPage() {
  const { can } = useAuth();
  const [create, setCreate] = useState(false);
  const [dept, setDept] = useState("");
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["dashboards"], queryFn: () => api<Dashboard[]>("/api/dashboards") });
  const del = useMutation({
    mutationFn: (id: string) => api(`/api/dashboards/${id}`, { method: "DELETE" }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["dashboards"] }); toast("Dashboard deleted"); },
  });
  const dup = useMutation({
    mutationFn: (id: string) => api(`/api/dashboards/${id}/duplicate`, { method: "POST" }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["dashboards"] }); toast("Dashboard duplicated"); },
  });
  const list = (q.data || []).filter((d) => !dept || d.department === dept);
  const depts = [...new Set((q.data || []).map((d) => d.department))];
  return (
    <>
      <PageHeader
        title="Dashboards"
        subtitle="Interactive, department-specific dashboards built with drag and drop."
        actions={
          <>
            {depts.length > 1 && (
              <Select className="w-44" value={dept} onChange={(e) => setDept(e.target.value)}>
                <option value="">All departments</option>
                {depts.map((d) => <option key={d}>{d}</option>)}
              </Select>
            )}
            {can("dashboards.edit") && <Button onClick={() => setCreate(true)} icon={<Plus className="size-4" />}>Create Dashboard</Button>}
          </>
        }
      />
      {q.isLoading ? (
        <Spinner />
      ) : !list.length ? (
        <Empty icon={<LayoutDashboard className="size-6" />} title="No dashboards yet" text="Create a dashboard from scratch or let NOVARQ auto-build one from a dataset." action={can("dashboards.edit") && <Button onClick={() => setCreate(true)}>Create Dashboard</Button>} />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {list.map((d) => (
            <Card key={d.id} className="group flex flex-col p-4 transition hover:border-brand-300 hover:shadow-md">
              <Link to={`/dashboards/${d.id}`} className="flex-1">
                <div className="mb-3 flex h-24 items-end gap-1 rounded-lg bg-gradient-to-br from-navy-900 to-navy-700 p-3">
                  {[40, 65, 50, 80, 60, 90, 70].map((h, i) => (
                    <div key={i} className="flex-1 rounded-t bg-brand-500/70" style={{ height: `${h}%` }} />
                  ))}
                </div>
                <div className="flex items-center gap-2">
                  <h3 className="flex-1 truncate font-semibold text-navy-900">{d.name}</h3>
                  <Badge tone="blue">{d.department}</Badge>
                </div>
                <p className="mt-0.5 line-clamp-1 text-xs text-slate-500">{d.description || `${d.widget_count} widgets · ${d.pages.length} page(s)`}</p>
              </Link>
              <div className="mt-3 flex items-center justify-between border-t border-slate-100 pt-2.5 text-xs text-slate-500">
                <span>Updated {timeAgo(d.updated_at)}</span>
                <div className="flex gap-1 opacity-70 group-hover:opacity-100">
                  {can("dashboards.edit") && (
                    <button title="Duplicate" onClick={() => dup.mutate(d.id)} className="rounded p-1 hover:bg-slate-100"><Copy className="size-3.5" /></button>
                  )}
                  {can("dashboards.delete") && (
                    <button title="Delete" onClick={() => window.confirm(`Delete “${d.name}”?`) && del.mutate(d.id)} className="rounded p-1 hover:bg-red-50 hover:text-red-600"><Trash2 className="size-3.5" /></button>
                  )}
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}
      <CreateDashboardModal open={create} onClose={() => setCreate(false)} />
    </>
  );
}

export function ReportsPage() {
  const toast = useToast();
  const q = useQuery({ queryKey: ["dashboards"], queryFn: () => api<Dashboard[]>("/api/dashboards") });
  const [busy, setBusy] = useState<string | null>(null);
  const run = async (d: Dashboard, kind: "pdf" | "xlsx") => {
    setBusy(d.id + kind);
    try {
      const preset = d.settings?.date_preset;
      await download(`/api/dashboards/${d.id}/export/${kind}`, { body: { runtime: preset === "custom" ? { date_range: { start: d.settings.start, end: d.settings.end }, filters: [] } : { filters: [] } } });
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(null);
    }
  };
  return (
    <>
      <PageHeader title="Reports" subtitle="Generate PDF and Excel reports from any dashboard. Scheduled email delivery arrives in a later phase." />
      {q.isLoading ? <Spinner /> : !q.data?.length ? (
        <Empty icon={<FileText className="size-6" />} title="No reports yet" text="Reports are generated from dashboards. Create a dashboard first." />
      ) : (
        <Card>
          <table className="w-full text-sm">
            <thead className="border-b border-slate-200 text-left text-xs text-slate-500">
              <tr>
                <th className="px-4 py-2.5 font-medium">Report source</th>
                <th className="hidden px-4 py-2.5 font-medium sm:table-cell">Department</th>
                <th className="hidden px-4 py-2.5 font-medium md:table-cell">Widgets</th>
                <th className="px-4 py-2.5 text-right font-medium">Generate</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {q.data.map((d) => (
                <tr key={d.id}>
                  <td className="px-4 py-2.5"><Link to={`/dashboards/${d.id}`} className="font-medium text-navy-900 hover:text-brand-700">{d.name}</Link></td>
                  <td className="hidden px-4 py-2.5 sm:table-cell"><Badge tone="blue">{d.department}</Badge></td>
                  <td className="hidden px-4 py-2.5 text-slate-500 md:table-cell">{d.widget_count}</td>
                  <td className="px-4 py-2.5">
                    <div className="flex justify-end gap-1.5">
                      <Button size="sm" variant="secondary" loading={busy === d.id + "pdf"} onClick={() => run(d, "pdf")} icon={<FileText className="size-3.5" />}>PDF</Button>
                      <Button size="sm" variant="secondary" loading={busy === d.id + "xlsx"} onClick={() => run(d, "xlsx")} icon={<FileSpreadsheet className="size-3.5" />}>Excel</Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </>
  );
}
