"use client";
import Link from "next/link";
import { useState } from "react";
import { Bot, Pause, Play, Power } from "lucide-react";
import { useApi } from "@/lib/hooks";
import { useAuth } from "@/lib/auth";
import { api } from "@/lib/api";
import { BotAvatar, Button, Card, Empty, Loading, PageHeader, StatusBadge, Tabs, useToast, Badge } from "@/components/ui";
import { timeAgo } from "@/lib/utils";

export default function Employees() {
  const [tab, setTab] = useState("all");
  const { data, loading, reload } = useApi<any[]>(`/employees${tab !== "all" ? `?status=${tab}` : ""}`);
  const { can } = useAuth();
  const toast = useToast();
  async function act(id: string, action: string) {
    try { await api(`/employees/${id}/${action}`, { method: "POST" }); toast(`Employee ${action}d`); reload(true); } catch (e: any) { toast(e.message, "err"); }
  }
  return (
    <div>
      <PageHeader title="Digital Employees" description="Create, configure, activate, pause and deactivate your bots." icon={<Bot className="h-5 w-5" />}
        actions={can("employees.write") && <Button asChild><Link href="/employees/new">Create digital employee</Link></Button>} />
      <div className="mb-4"><Tabs value={tab} onChange={setTab} tabs={["all", "active", "paused", "draft", "inactive"].map((v) => ({ value: v, label: v[0].toUpperCase() + v.slice(1) }))} /></div>
      {loading ? <Loading /> : (data || []).length === 0 ? <Card><Empty title="No digital employees" description="Hire your first bot from a template in onboarding or create one from scratch." /></Card> : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {data!.map((e) => (
            <Card key={e.id} className="flex flex-col p-5">
              <div className="flex items-start gap-3">
                <BotAvatar name={e.name} avatar={e.avatar} size={44} />
                <div className="min-w-0 flex-1">
                  <Link href={`/employees/${e.id}`} className="block truncate font-semibold text-navy-900 hover:text-electric-600">{e.name}</Link>
                  <p className="truncate text-xs text-slate-500">{e.role_title || "—"} · {e.department || "No department"}</p>
                </div>
                <StatusBadge status={e.status} />
              </div>
              <div className="mt-4 grid grid-cols-3 gap-2 rounded-lg bg-slate-50 p-3 text-center">
                <div><p className="text-lg font-semibold text-navy-900">{e.stats.executions ?? 0}</p><p className="text-[11px] text-slate-500">Runs</p></div>
                <div><p className="text-lg font-semibold text-navy-900">{e.stats.success_rate != null ? `${e.stats.success_rate}%` : "—"}</p><p className="text-[11px] text-slate-500">Success</p></div>
                <div><p className="text-lg font-semibold text-navy-900">{e.stats.workflows ?? 0}</p><p className="text-[11px] text-slate-500">Workflows</p></div>
              </div>
              <div className="mt-3 flex flex-wrap gap-1">{(e.skills || []).slice(0, 4).map((s: string) => <Badge key={s} tone="blue">{s}</Badge>)}</div>
              <p className="mt-3 text-xs text-slate-500">Supervisor: {e.supervisor || "—"} · Last run {timeAgo(e.stats.last_run_at)}</p>
              {can("employees.write") && (
                <div className="mt-4 flex gap-2 border-t pt-4">
                  {e.status !== "active" && <Button size="sm" variant="success" onClick={() => act(e.id, "activate")}><Play className="h-3.5 w-3.5" />Activate</Button>}
                  {e.status === "active" && <Button size="sm" variant="outline" onClick={() => act(e.id, "pause")}><Pause className="h-3.5 w-3.5" />Pause</Button>}
                  {e.status !== "inactive" && <Button size="sm" variant="ghost" onClick={() => act(e.id, "deactivate")}><Power className="h-3.5 w-3.5" />Deactivate</Button>}
                  <Button size="sm" variant="link" className="ml-auto" asChild><Link href={`/employees/${e.id}`}>Configure</Link></Button>
                </div>
              )}
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
