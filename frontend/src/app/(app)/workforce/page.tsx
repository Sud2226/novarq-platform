"use client";
import Link from "next/link";
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Users2, Clock, IndianRupee, Bot } from "lucide-react";
import { useApi } from "@/lib/hooks";
import { BotAvatar, Card, CardBody, CardHeader, Empty, Loading, PageHeader, Stat, StatusBadge, Table, Td, Th, Button } from "@/components/ui";
import { inr, timeAgo } from "@/lib/utils";

const COLORS: Record<string, string> = { active: "#10b981", paused: "#f59e0b", draft: "#94a3b8", inactive: "#475569" };

export default function Workforce() {
  const { data, loading } = useApi<any>("/workforce/overview", { poll: 15000 });
  if (loading || !data) return <Loading />;
  const emps = data.employees as any[];
  const pie = Object.entries(data.by_status).map(([k, v]) => ({ name: k, value: v as number }));
  const bars = emps.map((e) => ({ name: e.name.replace(/ (Bot|Assistant)$/, ""), succeeded: e.stats.succeeded || 0, failed: e.stats.failed || 0 }));
  return (
    <div>
      <PageHeader title="AI Workforce" description="Performance of every digital employee, from real execution history." icon={<Users2 className="h-5 w-5" />}
        actions={<Button asChild><Link href="/employees/new">Hire digital employee</Link></Button>} />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label="Digital employees" value={emps.length} icon={<Bot className="h-4 w-4" />} tone="navy" />
        <Stat label="Active now" value={data.by_status.active || 0} tone="green" icon={<Users2 className="h-4 w-4" />} />
        <Stat label="Hours saved" value={data.hours_saved} icon={<Clock className="h-4 w-4" />} />
        <Stat label="Estimated savings" value={inr(data.estimated_savings_inr)} icon={<IndianRupee className="h-4 w-4" />} tone="violet" hint={`at ${inr(data.hourly_cost_inr)}/hour (Settings)`} />
      </div>
      {emps.length === 0 ? <Card className="mt-6"><Empty title="No digital employees yet" action={<Button asChild><Link href="/employees/new">Create one</Link></Button>} /></Card> : (
        <>
          <div className="mt-6 grid gap-6 xl:grid-cols-3">
            <Card className="xl:col-span-2">
              <CardHeader title="Executions by digital employee" />
              <CardBody className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={bars} margin={{ left: -20 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#eef2f7" vertical={false} />
                    <XAxis dataKey="name" tick={{ fontSize: 10, fill: "#64748b" }} interval={0} axisLine={false} tickLine={false} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#64748b" }} axisLine={false} tickLine={false} />
                    <Tooltip contentStyle={{ borderRadius: 10, fontSize: 12 }} />
                    <Bar dataKey="succeeded" stackId="a" fill="#2F6BFF" name="Succeeded" />
                    <Bar dataKey="failed" stackId="a" fill="#e11d48" name="Failed" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </CardBody>
            </Card>
            <Card>
              <CardHeader title="Status mix" />
              <CardBody className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie data={pie} dataKey="value" nameKey="name" innerRadius={60} outerRadius={95} paddingAngle={3}>
                      {pie.map((p) => <Cell key={p.name} fill={COLORS[p.name] || "#64748b"} />)}
                    </Pie>
                    <Tooltip />
                  </PieChart>
                </ResponsiveContainer>
              </CardBody>
            </Card>
          </div>
          <Card className="mt-6">
            <CardHeader title="Workforce roster" />
            <Table>
              <thead><tr><Th>Employee</Th><Th>Department</Th><Th>Status</Th><Th>Workflows</Th><Th>Runs</Th><Th>Success rate</Th><Th>Hours saved</Th><Th>Last run</Th></tr></thead>
              <tbody>
                {emps.map((e) => (
                  <tr key={e.id} className="hover:bg-slate-50/60">
                    <Td><Link href={`/employees/${e.id}`} className="flex items-center gap-3"><BotAvatar name={e.name} avatar={e.avatar} size={32} /><div><p className="font-medium text-slate-900">{e.name}</p><p className="text-xs text-slate-500">{e.role_title}</p></div></Link></Td>
                    <Td>{e.department || "—"}</Td>
                    <Td><StatusBadge status={e.status} /></Td>
                    <Td>{e.stats.workflows ?? 0}</Td>
                    <Td>{e.stats.executions ?? 0}</Td>
                    <Td>{e.stats.success_rate != null ? `${e.stats.success_rate}%` : "—"}</Td>
                    <Td>{e.hours_saved}</Td>
                    <Td className="text-xs text-slate-500">{timeAgo(e.stats.last_run_at)}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          </Card>
        </>
      )}
    </div>
  );
}
