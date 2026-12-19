"use client";
import { useEffect, useState } from "react";
import { Settings, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useAuth } from "@/lib/auth";
import { INDUSTRIES, ORG_TYPES } from "@/lib/constants";
import { Button, Card, CardBody, CardHeader, ErrorBox, Field, Input, PageHeader, Select, Switch, Table, Td, Textarea, Th, useToast } from "@/components/ui";
import { titleCase } from "@/lib/utils";

export default function OrgSettings() {
  const { data: org, reload } = useApi<any>("/org");
  const { data: depts, reload: reloadDepts } = useApi<any[]>("/departments");
  const { data: policies, reload: reloadPol } = useApi<any[]>("/approval-policies");
  const { data: roles } = useApi<any[]>("/roles");
  const { can, refresh } = useAuth();
  const manage = can("org.manage");
  const toast = useToast();
  const [f, setF] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const [newDept, setNewDept] = useState("");
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  useEffect(() => { if (org) setF({ ...org, allowed_domains: (org.settings.allowed_domains || []).join(", "), retention_days: org.settings.retention_days ?? 365, hourly_cost_inr: org.settings.hourly_cost_inr ?? 400 }); }, [org]);
  if (!f) return null;
  async function save() {
    setErr(null);
    try {
      await api("/org", { method: "PATCH", body: { name: f.name, org_type: f.org_type, industry: f.industry, gstin: f.gstin || null, address: f.address, timezone: f.timezone,
        settings: { allowed_domains: f.allowed_domains.split(",").map((x: string) => x.trim()).filter(Boolean), retention_days: Number(f.retention_days), hourly_cost_inr: Number(f.hourly_cost_inr) } } });
      toast("Settings saved"); reload(true); refresh();
    } catch (e: any) { setErr(e.message); }
  }
  return (
    <div>
      <PageHeader title="Organisation Settings" description="Company profile, departments, governance and security configuration." icon={<Settings className="h-5 w-5" />} />
      <div className="grid gap-6 xl:grid-cols-3">
        <div className="space-y-6 xl:col-span-2">
          <Card>
            <CardHeader title="Company profile" />
            <CardBody className="grid gap-4 sm:grid-cols-2">
              <ErrorBox message={err} />
              <Field label="Organisation name" className="sm:col-span-2"><Input disabled={!manage} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
              <Field label="Type"><Select disabled={!manage} value={f.org_type} onChange={(v) => setF({ ...f, org_type: v })} options={ORG_TYPES} /></Field>
              <Field label="Industry"><Select disabled={!manage} value={f.industry} onChange={(v) => setF({ ...f, industry: v })} options={Array.from(new Set([f.industry, ...INDUSTRIES]))} /></Field>
              <Field label="GSTIN"><Input disabled={!manage} value={f.gstin || ""} onChange={(e) => setF({ ...f, gstin: e.target.value.toUpperCase() })} maxLength={15} /></Field>
              <Field label="Timezone"><Input disabled={!manage} value={f.timezone} onChange={(e) => setF({ ...f, timezone: e.target.value })} /></Field>
              <Field label="Address" className="sm:col-span-2"><Textarea disabled={!manage} value={f.address || ""} onChange={(e) => setF({ ...f, address: e.target.value })} /></Field>
            </CardBody>
          </Card>
          <Card>
            <CardHeader title="Automation & security configuration" />
            <CardBody className="grid gap-4 sm:grid-cols-2">
              <Field label="Allowed automation domains" hint="comma separated; REST & browser nodes" className="sm:col-span-2"><Input disabled={!manage} value={f.allowed_domains} onChange={(e) => setF({ ...f, allowed_domains: e.target.value })} placeholder="api.tally.example.com, portal.vendor.in" /></Field>
              <Field label="Data retention (days)" hint="0 = keep forever; purges logs, emails, documents"><Input disabled={!manage} type="number" value={f.retention_days} onChange={(e) => setF({ ...f, retention_days: e.target.value })} /></Field>
              <Field label="Loaded hourly cost of staff (INR)" hint="for savings estimates"><Input disabled={!manage} type="number" value={f.hourly_cost_inr} onChange={(e) => setF({ ...f, hourly_cost_inr: e.target.value })} /></Field>
              {manage && <div className="sm:col-span-2"><Button onClick={save}>Save settings</Button></div>}
            </CardBody>
          </Card>
          <Card>
            <CardHeader title="Approval policies" description="Consequential actions are blocked at runtime unless a human approval step precedes them (above the optional amount threshold)." />
            <Table><thead><tr><Th>Action</Th><Th>Requires approval</Th><Th>Approver role</Th><Th>Only above amount (INR)</Th></tr></thead><tbody>
              {(policies || []).map((p) => <PolicyRow key={p.id} p={p} roles={roles || []} disabled={!manage} onSaved={() => reloadPol(true)} />)}
            </tbody></Table>
          </Card>
        </div>
        <div className="space-y-6">
          <Card>
            <CardHeader title="Departments" />
            <div className="divide-y divide-slate-100">
              {(depts || []).map((d) => (
                <div key={d.id} className="flex items-center justify-between px-5 py-2.5 text-sm"><span>{d.name} <span className="text-xs text-slate-400">{d.user_count} users</span></span>
                  {manage && <button className="text-slate-400 hover:text-rose-600" onClick={async () => { await api(`/departments/${d.id}`, { method: "DELETE" }); reloadDepts(true); }}><Trash2 className="h-4 w-4" /></button>}</div>
              ))}
            </div>
            {manage && <div className="flex gap-2 border-t p-4"><Input placeholder="New department" value={newDept} onChange={(e) => setNewDept(e.target.value)} /><Button variant="outline" disabled={!newDept} onClick={async () => { await api("/departments", { body: { name: newDept } }); setNewDept(""); reloadDepts(true); }}>Add</Button></div>}
          </Card>
          <Card>
            <CardHeader title="Change password" description="Signs out all other sessions." />
            <CardBody className="space-y-3">
              <Input type="password" placeholder="Current password" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} />
              <Input type="password" placeholder="New password" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} />
              <Button variant="outline" onClick={async () => { try { const r = await api("/auth/change-password", { body: pw }); localStorage.setItem("novarq_token", r.access_token); setPw({ current_password: "", new_password: "" }); toast("Password changed"); } catch (e: any) { toast(e.message, "err"); } }}>Update password</Button>
            </CardBody>
          </Card>
        </div>
      </div>
    </div>
  );
}

function PolicyRow({ p, roles, disabled, onSaved }: { p: any; roles: any[]; disabled: boolean; onSaved: () => void }) {
  const [v, setV] = useState(p);
  const toast = useToast();
  async function save(next: any) {
    setV(next);
    try { await api(`/approval-policies/${p.id}`, { method: "PUT", body: { requires_approval: next.requires_approval, approver_role: next.approver_role, amount_threshold: next.amount_threshold === "" || next.amount_threshold === null ? null : Number(next.amount_threshold) } }); onSaved(); toast("Policy updated"); } catch (e: any) { toast(e.message, "err"); }
  }
  return (
    <tr><Td><p className="font-mono text-xs font-medium">{p.action}</p><p className="text-xs text-slate-500">{p.description}</p></Td>
      <Td><Switch checked={v.requires_approval} onChange={(x) => !disabled && save({ ...v, requires_approval: x })} /></Td>
      <Td><Select disabled={disabled} className="w-44" value={v.approver_role} onChange={(x) => save({ ...v, approver_role: x })} options={roles.map((r) => ({ value: r.key, label: r.name }))} /></Td>
      <Td><Input disabled={disabled} className="w-32" type="number" value={v.amount_threshold ?? ""} onChange={(e) => setV({ ...v, amount_threshold: e.target.value })} onBlur={() => save(v)} placeholder="always" /></Td></tr>
  );
}
