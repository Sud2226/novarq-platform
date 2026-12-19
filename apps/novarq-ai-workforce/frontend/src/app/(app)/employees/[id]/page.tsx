"use client";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useAuth } from "@/lib/auth";
import { BotAvatar, Button, Card, CardHeader, Empty, Loading, PageHeader, Stat, StatusBadge, Table, Td, Th, Tabs, useToast } from "@/components/ui";
import { EmployeeForm } from "@/components/employees/form";
import { fmtDate, ms, titleCase } from "@/lib/utils";

export default function EmployeeDetail() {
  const { id } = useParams<{ id: string }>();
  const { data: e, loading, reload } = useApi<any>(`/employees/${id}`);
  const [tab, setTab] = useState("overview");
  const { can } = useAuth();
  const toast = useToast();
  const router = useRouter();
  if (loading || !e) return <Loading />;
  async function act(action: string) {
    try { await api(`/employees/${id}/${action}`, { method: "POST" }); reload(true); toast(`Status updated`); } catch (err: any) { toast(err.message, "err"); }
  }
  return (
    <div>
      <div className="mb-6 flex flex-wrap items-center gap-4">
        <BotAvatar name={e.name} avatar={e.avatar} size={56} />
        <div className="flex-1">
          <div className="flex items-center gap-2"><h1 className="text-xl font-semibold text-navy-900">{e.name}</h1><StatusBadge status={e.status} /></div>
          <p className="text-sm text-slate-500">{e.role_title || "—"} · {e.department || "No department"} · Supervisor: {e.supervisor || "—"}</p>
        </div>
        {can("employees.write") && (
          <div className="flex gap-2">
            {e.status !== "active" && <Button variant="success" onClick={() => act("activate")}>Activate</Button>}
            {e.status === "active" && <Button variant="outline" onClick={() => act("pause")}>Pause</Button>}
            {e.status !== "inactive" && <Button variant="ghost" onClick={() => act("deactivate")}>Deactivate</Button>}
            <Button variant="ghost" className="text-rose-600" onClick={async () => { if (confirm("Delete this digital employee?")) { await api(`/employees/${id}`, { method: "DELETE" }); router.push("/employees"); } }}>Delete</Button>
          </div>
        )}
      </div>
      <div className="mb-5"><Tabs value={tab} onChange={setTab} tabs={[{ value: "overview", label: "Overview & history" }, ...(can("employees.write") ? [{ value: "config", label: "Configuration" }] : [])]} /></div>
      {tab === "overview" ? (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <Stat label="Executions" value={e.stats.executions ?? 0} />
            <Stat label="Task success rate" value={e.stats.success_rate != null ? `${e.stats.success_rate}%` : "—"} tone="green" />
            <Stat label="Failed" value={e.stats.failed ?? 0} tone="red" />
            <Stat label="Hours saved" value={(((e.stats.succeeded || 0) * e.hourly_minutes_saved) / 60).toFixed(1)} tone="navy" />
          </div>
          <div className="grid gap-6 xl:grid-cols-3">
            <Card>
              <CardHeader title="Responsibilities & skills" />
              <div className="space-y-3 p-5 text-sm">
                <ul className="list-disc space-y-1 pl-5 text-slate-700">{(e.responsibilities || []).map((r: string) => <li key={r}>{r}</li>)}</ul>
                <div className="flex flex-wrap gap-1">{(e.skills || []).map((s: string) => <span key={s} className="rounded-full bg-electric-50 px-2 py-0.5 text-xs text-electric-700">{s}</span>)}</div>
                <p className="text-xs text-slate-500">Schedule: {(e.schedule?.days || []).join(", ") || "—"} {e.schedule?.start}–{e.schedule?.end}</p>
                <p className="text-xs text-slate-500">Allowed actions: {(e.permissions?.allowed_actions || []).join(", ") || "all catalog actions (approval policies apply)"}</p>
              </div>
            </Card>
            <Card className="xl:col-span-2">
              <CardHeader title="Assigned workflows" />
              {e.workflows.length === 0 ? <Empty title="No workflows assigned" description="Assign this employee in a workflow's settings in the builder." /> : (
                <Table><thead><tr><Th>Workflow</Th><Th>Trigger</Th><Th>Status</Th></tr></thead><tbody>
                  {e.workflows.map((w: any) => <tr key={w.id}><Td><Link className="font-medium text-electric-600" href={`/workflows/${w.id}`}>{w.name}</Link></Td><Td>{titleCase(w.trigger_type)}</Td><Td><StatusBadge status={w.status} /></Td></tr>)}
                </tbody></Table>
              )}
            </Card>
          </div>
          <Card>
            <CardHeader title="Execution history" />
            {e.history.length === 0 ? <Empty title="No executions yet" /> : (
              <Table><thead><tr><Th>Workflow</Th><Th>Trigger</Th><Th>Status</Th><Th>Started</Th><Th>Duration</Th><Th></Th></tr></thead><tbody>
                {e.history.map((x: any) => (
                  <tr key={x.id}><Td>{x.workflow}</Td><Td>{titleCase(x.trigger_type)}</Td><Td><StatusBadge status={x.status} /></Td><Td>{fmtDate(x.created_at)}</Td><Td>{ms(x.duration_ms)}</Td><Td><Link className="text-electric-600" href={`/executions/${x.id}`}>View</Link></Td></tr>
                ))}
              </tbody></Table>
            )}
          </Card>
        </div>
      ) : (
        <EmployeeForm initial={{ ...e, responsibilities: e.responsibilities || [], permissions: e.permissions || {}, schedule: e.schedule || {} }} submitLabel="Save changes"
          onSubmit={async (d) => {
            const { name, role_title, avatar, department_id, responsibilities, skills, connected_apps, schedule, supervisor_id, permissions, hourly_minutes_saved } = d;
            await api(`/employees/${id}`, { method: "PATCH", body: { name, role_title, avatar, department_id, responsibilities: responsibilities.filter(Boolean), skills, connected_apps, schedule, supervisor_id, permissions, hourly_minutes_saved } });
            toast("Saved"); reload(true); setTab("overview");
          }} />
      )}
    </div>
  );
}
