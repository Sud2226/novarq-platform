"use client";
import Link from "next/link";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Bot, CheckCircle2, Clock, FileScan, ListChecks, PlayCircle, ShieldCheck, XCircle, Zap, Activity } from "lucide-react";
import { useApi } from "@/lib/hooks";
import { useAuth } from "@/lib/auth";
import { Card, CardBody, CardHeader, Empty, Loading, PageHeader, Stat, StatusBadge, Button } from "@/components/ui";
import { timeAgo, titleCase } from "@/lib/utils";

export default function Dashboard() {
  const { me, can } = useAuth();
  const { data: s, loading } = useApi<any>(can("reports.read") ? "/dashboard/summary" : null, { poll: 10000 });
  const { data: trends } = useApi<any[]>(can("reports.read") ? "/dashboard/trends?days=14" : null, { poll: 30000 });
  const { data: act } = useApi<any>(can("reports.read") ? "/dashboard/activity" : null, { poll: 5000 });
  if (!can("reports.read")) return <Empty title="No dashboard access" description="Your role cannot view analytics." />;
  if (loading || !s) return <Loading />;
  const success = s.workflows_executed ? Math.round((100 * s.successful_executions) / Math.max(1, s.successful_executions + s.failed_executions)) : null;
  const t = (trends || []).map((d) => ({ ...d, label: new Date(d.date).toLocaleDateString("en-IN", { day: "2-digit", month: "short" }) }));

  return (
    <div>
      <PageHeader title={`Good ${new Date().getHours() < 12 ? "morning" : new Date().getHours() < 17 ? "afternoon" : "evening"}, ${me?.user.full_name.split(" ")[0]}`}
        description="Live view of your digital workforce, computed from your organisation's records."
        actions={<><Button variant="outline" asChild><Link href="/copilot">Ask Copilot</Link></Button><Button asChild><Link href="/builder">New automation</Link></Button></>} />
      <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-5">
        <Stat label="Total digital employees" value={s.total_digital_employees} icon={<Bot className="h-4 w-4" />} tone="navy" />
        <Stat label="Active bots" value={s.active_bots} icon={<Zap className="h-4 w-4" />} hint={`${s.active_workflows} active workflows`} />
        <Stat label="Workflows executed" value={s.workflows_executed} icon={<PlayCircle className="h-4 w-4" />} hint={`${s.running_executions} in progress`} tone="violet" />
        <Stat label="Successful executions" value={s.successful_executions} icon={<CheckCircle2 className="h-4 w-4" />} tone="green" hint={success !== null ? `${success}% success rate` : "No runs yet"} />
        <Stat label="Failed executions" value={s.failed_executions} icon={<XCircle className="h-4 w-4" />} tone="red" />
        <Stat label="Documents processed" value={s.documents_processed} icon={<FileScan className="h-4 w-4" />} />
        <Stat label="Pending approvals" value={s.pending_approvals} icon={<ShieldCheck className="h-4 w-4" />} tone="amber" hint={<Link className="text-electric-600" href="/approvals">Open Approval Centre</Link>} />
        <Stat label="Tasks completed" value={s.tasks_completed} icon={<ListChecks className="h-4 w-4" />} tone="green" hint={`${s.open_tasks} open`} />
        <Stat label="Estimated hours saved" value={s.estimated_hours_saved} icon={<Clock className="h-4 w-4" />} tone="navy" hint="Successful runs × minutes per task" />
        <Stat label="Emails received" value={s.emails_received} icon={<Activity className="h-4 w-4" />} tone="violet" />
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader title="Automation trends" description="Executions per day (last 14 days)" />
          <CardBody className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={t} margin={{ left: -20, right: 8 }}>
                <defs>
                  <linearGradient id="g1" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#2F6BFF" stopOpacity={0.35} /><stop offset="100%" stopColor="#2F6BFF" stopOpacity={0} /></linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#eef2f7" vertical={false} />
                <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#64748b" }} axisLine={false} tickLine={false} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#64748b" }} axisLine={false} tickLine={false} />
                <Tooltip contentStyle={{ borderRadius: 10, border: "1px solid #e2e8f0", fontSize: 12 }} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Area type="monotone" dataKey="succeeded" name="Succeeded" stroke="#2F6BFF" strokeWidth={2} fill="url(#g1)" />
                <Area type="monotone" dataKey="failed" name="Failed" stroke="#e11d48" strokeWidth={2} fill="transparent" />
              </AreaChart>
            </ResponsiveContainer>
          </CardBody>
        </Card>
        <Card>
          <CardHeader title="Live execution status" description="Queued, running and waiting runs" action={<Link href="/executions" className="text-xs text-electric-600">View all</Link>} />
          <div className="divide-y divide-slate-100">
            {(act?.live || []).length === 0 && <Empty title="Nothing running right now" description="Runs appear here as soon as a trigger fires." />}
            {(act?.live || []).map((x: any) => (
              <Link key={x.id} href={`/executions/${x.id}`} className="flex items-center justify-between px-5 py-3 hover:bg-slate-50">
                <div><p className="text-sm font-medium text-slate-800">{x.workflow}</p><p className="text-xs text-slate-500">{timeAgo(x.created_at)}</p></div>
                <StatusBadge status={x.status} />
              </Link>
            ))}
          </div>
        </Card>
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-3">
        <Card>
          <CardHeader title="Documents per day" />
          <CardBody className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={t} margin={{ left: -20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#eef2f7" vertical={false} />
                <XAxis dataKey="label" tick={{ fontSize: 10, fill: "#64748b" }} axisLine={false} tickLine={false} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#64748b" }} axisLine={false} tickLine={false} />
                <Tooltip contentStyle={{ borderRadius: 10, fontSize: 12 }} />
                <Bar dataKey="documents" name="Documents" fill="#0A1530" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardBody>
        </Card>
        <Card className="xl:col-span-2">
          <CardHeader title="Recent activity" description="From the audit trail" action={can("audit.read") ? <Link href="/audit" className="text-xs text-electric-600">Audit logs</Link> : undefined} />
          <div className="divide-y divide-slate-100">
            {(act?.recent || []).slice(0, 8).map((a: any) => (
              <div key={a.id} className="flex items-center justify-between px-5 py-2.5 text-sm">
                <div className="flex items-center gap-3">
                  <span className={`h-2 w-2 rounded-full ${a.actor_type === "bot" ? "bg-electric-500" : a.actor_type === "copilot" ? "bg-violet-500" : "bg-slate-400"}`} />
                  <span className="font-medium text-slate-700">{a.actor || titleCase(a.actor_type)}</span>
                  <span className="text-slate-500">{titleCase(a.action)}</span>
                </div>
                <span className="text-xs text-slate-400">{timeAgo(a.created_at)}</span>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
