"use client";
import { useState } from "react";
import { useApi } from "@/lib/hooks";
import { AVATARS, BotAvatar, Button, Card, CardBody, CardHeader, ErrorBox, Field, Input, Select, Textarea } from "@/components/ui";
import { cn } from "@/lib/utils";

const SKILLS = ["email.read", "email.classify", "email.draft_reply", "email.send", "document.ocr", "document.extract_data", "data.validate",
  "excel.read", "excel.write", "csv.read", "db.query", "db.update", "crm.create_lead", "crm.assign", "http.request", "browser.*", "task.create", "approval.request"];
const DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];

export type EmployeeDraft = {
  name: string; role_title: string; avatar: string; department_id?: string | null; responsibilities: string[]; skills: string[];
  connected_apps: string[]; schedule: { days?: string[]; start?: string; end?: string }; supervisor_id?: string | null;
  permissions: { allowed_actions?: string[] }; hourly_minutes_saved: number;
};

export const emptyEmployee: EmployeeDraft = {
  name: "", role_title: "", avatar: "bot-blue", department_id: null, responsibilities: [], skills: [], connected_apps: [],
  schedule: { days: ["mon", "tue", "wed", "thu", "fri"], start: "09:00", end: "19:00" }, supervisor_id: null, permissions: { allowed_actions: [] }, hourly_minutes_saved: 6,
};

export function EmployeeForm({ initial, onSubmit, submitLabel }: { initial: EmployeeDraft; onSubmit: (d: EmployeeDraft) => Promise<void>; submitLabel: string }) {
  const [d, setD] = useState<EmployeeDraft>(initial);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const { data: depts } = useApi<any[]>("/departments");
  const { data: users } = useApi<any[]>("/users");
  const { data: apps } = useApi<any[]>("/applications");
  const { data: integ } = useApi<any[]>("/integrations");
  const set = (patch: Partial<EmployeeDraft>) => setD((x) => ({ ...x, ...patch }));
  const toggle = (list: string[], v: string) => (list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);
  const connectable = [...(apps || []).map((a) => ({ id: a.id, name: a.name, kind: a.kind })), ...(integ || []).map((i) => ({ id: i.id, name: i.name, kind: i.type }))];

  async function submit() {
    setBusy(true); setErr(null);
    try { await onSubmit(d); } catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  }

  return (
    <div className="grid gap-6 xl:grid-cols-3">
      <div className="space-y-6 xl:col-span-2">
        <ErrorBox message={err} />
        <Card>
          <CardHeader title="Profile" />
          <CardBody className="grid gap-4 sm:grid-cols-2">
            <Field label="Employee name"><Input value={d.name} onChange={(e) => set({ name: e.target.value })} placeholder="Invoice Processing Bot" /></Field>
            <Field label="Role / title"><Input value={d.role_title} onChange={(e) => set({ role_title: e.target.value })} placeholder="Accounts payable clerk" /></Field>
            <Field label="Department"><Select value={d.department_id || ""} onChange={(v) => set({ department_id: v || null })} placeholder="No department" options={(depts || []).map((x) => ({ value: x.id, label: x.name }))} /></Field>
            <Field label="Human supervisor"><Select value={d.supervisor_id || ""} onChange={(v) => set({ supervisor_id: v || null })} placeholder="None" options={(users || []).map((u) => ({ value: u.id, label: `${u.full_name} (${u.role_name})` }))} /></Field>
            <Field label="Avatar" className="sm:col-span-2">
              <div className="flex flex-wrap gap-2">
                {AVATARS.map((a) => (
                  <button key={a} onClick={() => set({ avatar: a })} className={cn("rounded-xl p-0.5", d.avatar === a && "ring-2 ring-electric-500")}><BotAvatar name={d.name || "Bot"} avatar={a} size={36} /></button>
                ))}
              </div>
            </Field>
            <Field label="Responsibilities" hint="one per line" className="sm:col-span-2">
              <Textarea value={d.responsibilities.join("\n")} onChange={(e) => set({ responsibilities: e.target.value.split("\n") })} placeholder={"Read invoice emails\nExtract GST details"} />
            </Field>
          </CardBody>
        </Card>
        <Card>
          <CardHeader title="Skills & capabilities" description="Actions this employee can perform in workflows" />
          <CardBody className="flex flex-wrap gap-2">
            {SKILLS.map((s) => (
              <button key={s} onClick={() => set({ skills: toggle(d.skills, s) })} className={cn("rounded-full border px-3 py-1 text-xs font-medium", d.skills.includes(s) ? "border-electric-500 bg-electric-50 text-electric-700" : "border-slate-200 text-slate-600 hover:border-slate-300")}>{s}</button>
            ))}
          </CardBody>
        </Card>
        <Card>
          <CardHeader title="Permission configuration" description="If set, workflows run by this employee may only perform these actions (wildcards allowed, e.g. document.*). Leave empty to allow all catalog actions. Approval policies always apply." />
          <CardBody>
            <Input value={(d.permissions.allowed_actions || []).join(", ")} onChange={(e) => set({ permissions: { allowed_actions: e.target.value.split(",").map((x) => x.trim()).filter(Boolean) } })} placeholder="email.read, document.*, db.post_vendor_invoice" />
          </CardBody>
        </Card>
      </div>
      <div className="space-y-6">
        <Card>
          <CardHeader title="Working schedule" />
          <CardBody className="space-y-4">
            <div className="flex flex-wrap gap-1.5">
              {DAYS.map((x) => (
                <button key={x} onClick={() => set({ schedule: { ...d.schedule, days: toggle(d.schedule.days || [], x) } })} className={cn("h-8 w-10 rounded-lg text-xs font-medium capitalize", (d.schedule.days || []).includes(x) ? "bg-navy-900 text-white" : "bg-slate-100 text-slate-500")}>{x}</button>
              ))}
            </div>
            <div className="grid grid-cols-2 gap-3">
              <Field label="From"><Input type="time" value={d.schedule.start || ""} onChange={(e) => set({ schedule: { ...d.schedule, start: e.target.value } })} /></Field>
              <Field label="To"><Input type="time" value={d.schedule.end || ""} onChange={(e) => set({ schedule: { ...d.schedule, end: e.target.value } })} /></Field>
            </div>
            <Field label="Human minutes saved per successful run" hint="drives hours-saved metrics"><Input type="number" min={0} value={d.hourly_minutes_saved} onChange={(e) => set({ hourly_minutes_saved: parseInt(e.target.value || "0") })} /></Field>
          </CardBody>
        </Card>
        <Card>
          <CardHeader title="Connected applications" />
          <CardBody className="space-y-2">
            {connectable.length === 0 && <p className="text-sm text-slate-500">No applications or integrations yet. Add them under Integrations.</p>}
            {connectable.map((a) => (
              <label key={a.id} className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={d.connected_apps.includes(a.id)} onChange={() => set({ connected_apps: toggle(d.connected_apps, a.id) })} />
                {a.name} <span className="text-xs text-slate-400">({a.kind})</span>
              </label>
            ))}
          </CardBody>
        </Card>
        <Button className="w-full" size="lg" onClick={submit} loading={busy} disabled={d.name.trim().length < 2}>{submitLabel}</Button>
      </div>
    </div>
  );
}
