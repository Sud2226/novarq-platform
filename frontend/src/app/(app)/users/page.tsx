"use client";
import { useState } from "react";
import { Plus, UserCog } from "lucide-react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Card, CardHeader, Field, Input, Modal, Notice, PageHeader, Select, StatusBadge, Table, Td, Th, useToast } from "@/components/ui";
import { fmtDate } from "@/lib/utils";

export default function Users() {
  const { data: users, reload } = useApi<any[]>("/users");
  const { data: roles } = useApi<any[]>("/roles");
  const { data: depts } = useApi<any[]>("/departments");
  const { me, can } = useAuth();
  const manage = can("users.manage");
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ email: "", full_name: "", role: "viewer", department_id: "", job_title: "" });
  const [temp, setTemp] = useState<string | null>(null);
  const deptName = (id?: string) => (depts || []).find((d) => d.id === id)?.name || "—";
  async function invite() {
    try { const r = await api("/users", { body: { ...f, department_id: f.department_id || null } }); setTemp(`${r.email} / ${r.temporary_password}`); setOpen(false); reload(true); } catch (e: any) { toast(e.message, "err"); }
  }
  async function update(id: string, body: any) {
    try { await api(`/users/${id}`, { method: "PATCH", body }); reload(true); toast("User updated"); } catch (e: any) { toast(e.message, "err"); }
  }
  return (
    <div>
      <PageHeader title="User Management" description="People, roles and departments. Roles control what each person can see and do." icon={<UserCog className="h-5 w-5" />} actions={manage && <Button onClick={() => setOpen(true)}><Plus className="h-4 w-4" />Add user</Button>} />
      {temp && <div className="mb-4"><Notice tone="amber">User created. Temporary credentials (shown once, share securely): <b className="font-mono">{temp}</b>. Email invitations require an SMTP integration.</Notice></div>}
      <Card>
        <Table><thead><tr><Th>User</Th><Th>Role</Th><Th>Department</Th><Th>Status</Th><Th>Last login</Th></tr></thead><tbody>
          {(users || []).map((u) => (
            <tr key={u.id}>
              <Td><p className="font-medium text-navy-900">{u.full_name} {u.id === me?.user.id && <Badge tone="blue">you</Badge>}</p><p className="text-xs text-slate-500">{u.email}{u.job_title ? ` · ${u.job_title}` : ""}</p></Td>
              <Td>{manage && u.id !== me?.user.id ? <Select className="w-52" value={u.role} onChange={(v) => update(u.id, { role: v })} options={(roles || []).map((r) => ({ value: r.key, label: r.name }))} /> : <Badge tone="navy">{u.role_name}</Badge>}</Td>
              <Td>{manage ? <Select className="w-44" value={u.department_id || ""} onChange={(v) => update(u.id, { department_id: v || null })} placeholder="—" options={(depts || []).map((d) => ({ value: d.id, label: d.name }))} /> : deptName(u.department_id)}</Td>
              <Td>{manage && u.id !== me?.user.id ? <button onClick={() => update(u.id, { is_active: !u.is_active })}><StatusBadge status={u.is_active ? "active" : "inactive"} /></button> : <StatusBadge status={u.is_active ? "active" : "inactive"} />}</Td>
              <Td className="text-xs">{fmtDate(u.last_login_at)}</Td>
            </tr>
          ))}
        </tbody></Table>
      </Card>
      <Card className="mt-6">
        <CardHeader title="Roles & permissions" description="System roles. Permissions are enforced by the API on every request." />
        <div className="grid gap-3 p-5 md:grid-cols-2 xl:grid-cols-4">
          {(roles || []).map((r) => (
            <div key={r.key} className="rounded-lg border border-slate-100 p-3">
              <p className="text-sm font-semibold text-navy-900">{r.name}</p>
              <div className="mt-2 flex flex-wrap gap-1">{r.permissions.map((p: string) => <span key={p} className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-600">{p}</span>)}</div>
            </div>
          ))}
        </div>
      </Card>
      <Modal open={open} onClose={() => setOpen(false)} title="Add user" footer={<Button onClick={invite} disabled={!f.email || f.full_name.length < 2}>Create user</Button>}>
        <div className="space-y-3">
          <Field label="Full name"><Input value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} /></Field>
          <Field label="Email"><Input type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Role"><Select value={f.role} onChange={(v) => setF({ ...f, role: v })} options={(roles || []).map((r) => ({ value: r.key, label: r.name }))} /></Field>
            <Field label="Department"><Select value={f.department_id} onChange={(v) => setF({ ...f, department_id: v })} placeholder="—" options={(depts || []).map((d) => ({ value: d.id, label: d.name }))} /></Field>
          </div>
          <Field label="Job title"><Input value={f.job_title} onChange={(e) => setF({ ...f, job_title: e.target.value })} /></Field>
        </div>
      </Modal>
    </div>
  );
}
