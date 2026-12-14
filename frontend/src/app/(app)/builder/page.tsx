"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { LayoutTemplate, Plus, Workflow } from "lucide-react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Card, CardHeader, Empty, Field, Input, Loading, Modal, PageHeader, Select, StatusBadge, Table, Td, Textarea, Th, Tabs, useToast } from "@/components/ui";
import { TRIGGER_TYPES } from "@/lib/constants";
import { fmtDate, timeAgo, titleCase } from "@/lib/utils";

export default function Builder() {
  const { data: wfs, loading } = useApi<any[]>("/workflows");
  const { data: templates } = useApi<any[]>("/templates");
  const { data: emps } = useApi<any[]>("/employees");
  const { can } = useAuth();
  const router = useRouter();
  const toast = useToast();
  const [tab, setTab] = useState("workflows");
  const [industry, setIndustry] = useState("All");
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ name: "", description: "", trigger_type: "manual", digital_employee_id: "" });
  const [busy, setBusy] = useState<string | null>(null);

  async function create() {
    setBusy("new");
    try {
      const w = await api("/workflows", { body: { ...f, digital_employee_id: f.digital_employee_id || null, trigger_config: f.trigger_type === "schedule" ? { cron: "0 9 * * *" } : {} } });
      router.push(`/workflows/${w.id}`);
    } catch (e: any) { toast(e.message, "err"); setBusy(null); }
  }
  async function applyTemplate(key: string) {
    setBusy(key);
    try {
      const w = await api("/workflows/from-template", { body: { template_key: key } });
      toast("Workflow created from template");
      router.push(`/workflows/${w.id}`);
    } catch (e: any) { toast(e.message, "err"); setBusy(null); }
  }
  const industries = ["All", ...Array.from(new Set((templates || []).map((t) => t.industry)))];

  return (
    <div>
      <PageHeader title="RPA Bot Builder" description="Design automations visually, start from industry templates, and manage every workflow." icon={<Workflow className="h-5 w-5" />}
        actions={can("workflows.write") && <Button onClick={() => setOpen(true)}><Plus className="h-4 w-4" />Blank workflow</Button>} />
      <div className="mb-4"><Tabs value={tab} onChange={setTab} tabs={[{ value: "workflows", label: `Workflows (${wfs?.length ?? 0})` }, { value: "templates", label: "Industry templates" }]} /></div>
      {tab === "workflows" ? (
        loading ? <Loading /> : (wfs || []).length === 0 ? <Card><Empty title="No workflows yet" description="Start from a template or a blank canvas." action={<Button onClick={() => setTab("templates")}>Browse templates</Button>} /></Card> : (
          <Card>
            <Table>
              <thead><tr><Th>Workflow</Th><Th>Trigger</Th><Th>Digital employee</Th><Th>Status</Th><Th>Runs</Th><Th>Last run</Th><Th>Updated</Th></tr></thead>
              <tbody>
                {wfs!.map((w) => (
                  <tr key={w.id} className="hover:bg-slate-50/60">
                    <Td><Link href={`/workflows/${w.id}`} className="font-medium text-navy-900 hover:text-electric-600">{w.name}</Link><p className="line-clamp-1 max-w-md text-xs text-slate-500">{w.description}</p></Td>
                    <Td><Badge tone="blue">{titleCase(w.trigger_type)}</Badge>{w.trigger_config?.cron && <span className="ml-1 font-mono text-[11px] text-slate-500">{w.trigger_config.cron}</span>}</Td>
                    <Td>{w.digital_employee || "—"}</Td>
                    <Td><StatusBadge status={w.status} /></Td>
                    <Td>{w.stats.executions} <span className="text-xs text-slate-400">({w.stats.succeeded} ok)</span></Td>
                    <Td className="text-xs text-slate-500">{timeAgo(w.stats.last_run_at)}</Td>
                    <Td className="text-xs text-slate-500">{fmtDate(w.updated_at)}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          </Card>
        )
      ) : (
        <>
          <div className="mb-4 flex flex-wrap gap-2">{industries.map((i) => <button key={i} onClick={() => setIndustry(i)} className={`rounded-full px-3 py-1 text-xs font-medium ${industry === i ? "bg-navy-900 text-white" : "bg-white text-slate-600 ring-1 ring-slate-200"}`}>{i}</button>)}</div>
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {(templates || []).filter((t) => industry === "All" || t.industry === industry).map((t) => (
              <Card key={t.key} className="flex flex-col p-5">
                <div className="flex items-start justify-between gap-2">
                  <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-electric-50 text-electric-600"><LayoutTemplate className="h-4 w-4" /></div>
                  <div className="flex gap-1">{t.demo && <Badge tone="green">End-to-end demo</Badge>}<Badge>{t.industry}</Badge></div>
                </div>
                <p className="mt-3 font-semibold text-navy-900">{t.name}</p>
                <p className="mt-1 flex-1 text-sm text-slate-500">{t.description}</p>
                <div className="mt-3 flex flex-wrap gap-1">{t.steps.slice(0, 6).map((s: string, i: number) => <span key={i} className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-600">{s}</span>)}{t.steps.length > 6 && <span className="text-[10px] text-slate-400">+{t.steps.length - 6}</span>}</div>
                <p className="mt-3 text-xs text-slate-500">Trigger: {titleCase(t.trigger_type)}{t.employee ? ` · Employee: ${t.employee}` : ""}</p>
                {can("workflows.write") && <Button className="mt-4" variant="outline" loading={busy === t.key} onClick={() => applyTemplate(t.key)}>Use template</Button>}
              </Card>
            ))}
          </div>
        </>
      )}
      <Modal open={open} onClose={() => setOpen(false)} title="New workflow" footer={<><Button variant="ghost" onClick={() => setOpen(false)}>Cancel</Button><Button onClick={create} loading={busy === "new"} disabled={f.name.length < 2}>Create & open designer</Button></>}>
        <div className="space-y-4">
          <Field label="Name"><Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
          <Field label="Description"><Textarea value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></Field>
          <Field label="Trigger"><Select value={f.trigger_type} onChange={(v) => setF({ ...f, trigger_type: v })} options={TRIGGER_TYPES} /></Field>
          <Field label="Digital employee"><Select value={f.digital_employee_id} onChange={(v) => setF({ ...f, digital_employee_id: v })} placeholder="None" options={(emps || []).map((e) => ({ value: e.id, label: e.name }))} /></Field>
        </div>
      </Modal>
    </div>
  );
}
