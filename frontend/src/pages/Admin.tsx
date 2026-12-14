import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot, Network, Plus, ShieldCheck, UserPlus } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Badge, Button, Card, ErrorBox, Field, Input, Modal, PageHeader, Select, Spinner, Tabs, useToast } from "../components/ui";
import { api, tokenStore } from "../lib/api";
import { useAuth } from "../lib/auth";
import { fmtDate, setCurrency, timeAgo } from "../lib/format";
import type { Dataset, Org, User } from "../lib/types";

type Role = { id: string; name: string; description: string; permissions: string[]; is_system: boolean };
type Audit = { id: string; action: string; entity_type: string; entity_id: string; details: Record<string, unknown>; user_email: string | null; ip_address: string | null; created_at: string };

export function AdminPage() {
  const { can } = useAuth();
  const [tab, setTab] = useState<"users" | "roles" | "audit">("users");
  return (
    <>
      <PageHeader title="Administration" subtitle="Users, roles and permissions, and the audit trail for your organisation." />
      <Tabs value={tab} onChange={setTab} tabs={[{ key: "users", label: "Users" }, { key: "roles", label: "Roles & permissions" }, ...(can("audit.view") ? [{ key: "audit" as const, label: "Audit log" }] : [])]} />
      <div className="mt-4">
        {tab === "users" && <UsersTab />}
        {tab === "roles" && <RolesTab />}
        {tab === "audit" && <AuditTab />}
      </div>
    </>
  );
}

function UsersTab() {
  const { can, user: me } = useAuth();
  const qc = useQueryClient();
  const toast = useToast();
  const users = useQuery({ queryKey: ["users"], queryFn: () => api<User[]>("/api/org/users"), enabled: can("users.view") });
  const roles = useQuery({ queryKey: ["roles"], queryFn: () => api<Role[]>("/api/org/roles") });
  const [add, setAdd] = useState(false);
  const patch = useMutation({
    mutationFn: ({ id, body }: { id: string; body: object }) => api(`/api/org/users/${id}`, { method: "PATCH", body }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["users"] }); toast("User updated"); },
    onError: (e) => toast((e as Error).message, "error"),
  });
  if (!can("users.view")) return <p className="text-sm text-slate-500">You don't have permission to view members.</p>;
  if (users.isLoading) return <Spinner />;
  return (
    <Card>
      <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
        <span className="font-semibold text-navy-900">{users.data?.length} members</span>
        {can("org.manage") && <Button size="sm" onClick={() => setAdd(true)} icon={<UserPlus className="size-4" />}>Add user</Button>}
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-slate-200 text-left text-xs text-slate-500">
            <tr><th className="px-4 py-2 font-medium">Name</th><th className="px-4 py-2 font-medium">Role</th><th className="px-4 py-2 font-medium">Last sign-in</th><th className="px-4 py-2 font-medium">Status</th></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {users.data?.map((u) => (
              <tr key={u.id}>
                <td className="px-4 py-2.5"><div className="font-medium text-navy-900">{u.full_name}</div><div className="text-xs text-slate-500">{u.email}</div></td>
                <td className="px-4 py-2.5">
                  {can("org.manage") && u.id !== me?.id ? (
                    <Select className="h-8 w-32 text-xs" value={roles.data?.find((r) => r.name === u.role)?.id || ""} onChange={(e) => patch.mutate({ id: u.id, body: { role_id: e.target.value } })}>
                      {roles.data?.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
                    </Select>
                  ) : <Badge tone="blue">{u.role}</Badge>}
                </td>
                <td className="px-4 py-2.5 text-slate-500">{timeAgo(u.last_login_at)}</td>
                <td className="px-4 py-2.5">
                  {can("org.manage") && u.id !== me?.id ? (
                    <button onClick={() => patch.mutate({ id: u.id, body: { is_active: !u.is_active } })}>
                      <Badge tone={u.is_active ? "green" : "red"}>{u.is_active ? "Active" : "Deactivated"}</Badge>
                    </button>
                  ) : <Badge tone={u.is_active ? "green" : "red"}>{u.is_active ? "Active" : "Deactivated"}</Badge>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <AddUserModal open={add} onClose={() => setAdd(false)} roles={roles.data || []} />
    </Card>
  );
}

function AddUserModal({ open, onClose, roles }: { open: boolean; onClose: () => void; roles: Role[] }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [f, setF] = useState({ full_name: "", email: "", role_id: "", password: "" });
  useEffect(() => { if (roles.length && !f.role_id) setF((x) => ({ ...x, role_id: roles.find((r) => r.name === "Viewer")?.id || roles[0].id })); }, [roles, f.role_id]);
  const m = useMutation({
    mutationFn: () => api("/api/org/users", { body: f }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["users"] }); toast(`${f.email} added. Share the temporary password with them securely.`); onClose(); setF({ full_name: "", email: "", role_id: "", password: "" }); },
  });
  return (
    <Modal open={open} onClose={onClose} title="Add user" footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={m.isPending} onClick={() => m.mutate()}>Add user</Button></>}>
      <div className="space-y-3">
        {m.error && <ErrorBox error={m.error} />}
        <Field label="Full name"><Input value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} /></Field>
        <Field label="Email"><Input type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
        <Field label="Role"><Select value={f.role_id} onChange={(e) => setF({ ...f, role_id: e.target.value })}>{roles.map((r) => <option key={r.id} value={r.id}>{r.name} · {r.description}</option>)}</Select></Field>
        <Field label="Temporary password" hint="At least 8 characters. They can change it in Settings."><Input type="text" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} /></Field>
      </div>
    </Modal>
  );
}

function RolesTab() {
  const roles = useQuery({ queryKey: ["roles"], queryFn: () => api<Role[]>("/api/org/roles") });
  const perms = [...new Set((roles.data || []).flatMap((r) => r.permissions))].sort();
  if (roles.isLoading) return <Spinner />;
  return (
    <Card className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="border-b border-slate-200 text-xs text-slate-500">
          <tr><th className="px-4 py-2 text-left font-medium">Permission</th>{roles.data?.map((r) => <th key={r.id} className="px-4 py-2 font-medium">{r.name}</th>)}</tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {perms.map((p) => (
            <tr key={p}>
              <td className="px-4 py-2 font-mono text-xs text-slate-700">{p}</td>
              {roles.data?.map((r) => <td key={r.id} className="px-4 py-2 text-center">{r.permissions.includes(p) ? <ShieldCheck className="mx-auto size-4 text-emerald-600" /> : <span className="text-slate-300">–</span>}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="border-t border-slate-100 px-4 py-2.5 text-xs text-slate-500">Custom roles, dataset-level, row-level and column-level security are part of Phase 3 (advanced permissions).</p>
    </Card>
  );
}

function AuditTab() {
  const q = useQuery({ queryKey: ["audit"], queryFn: () => api<Audit[]>("/api/org/audit?limit=200") });
  if (q.isLoading) return <Spinner />;
  return (
    <Card>
      <ul className="divide-y divide-slate-100">
        {q.data?.map((a) => (
          <li key={a.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-2.5 text-sm">
            <Badge tone="violet">{a.action}</Badge>
            <span className="text-slate-700">{a.user_email || "system"}</span>
            <span className="flex-1 truncate text-xs text-slate-500">{Object.entries(a.details || {}).map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : v}`).join(" · ")}</span>
            <span className="text-xs text-slate-400">{fmtDate(a.created_at, true)}</span>
          </li>
        ))}
      </ul>
    </Card>
  );
}

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

export function SettingsPage() {
  const { can, refresh } = useAuth();
  const qc = useQueryClient();
  const toast = useToast();
  const org = useQuery({ queryKey: ["org"], queryFn: () => api<Org>("/api/org") });
  const [f, setF] = useState<Partial<Org>>({});
  useEffect(() => { if (org.data) setF(org.data); }, [org.data]);
  const save = useMutation({
    mutationFn: () => api<Org>("/api/org", { method: "PATCH", body: { name: f.name, fiscal_year_start_month: f.fiscal_year_start_month, currency: f.currency, timezone: f.timezone, retention_days: f.retention_days || null } }),
    onSuccess: (o) => { setCurrency(o.currency); qc.invalidateQueries(); refresh(); toast("Organisation settings saved"); },
    onError: (e) => toast((e as Error).message, "error"),
  });
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  const chpw = useMutation({
    mutationFn: () => api<{ access_token: string }>("/api/auth/change-password", { body: pw }),
    onSuccess: (r) => { tokenStore.set(r.access_token); setPw({ current_password: "", new_password: "" }); toast("Password changed. Other sessions were signed out."); },
    onError: (e) => toast((e as Error).message, "error"),
  });
  const manage = can("org.manage");
  if (org.isLoading) return <Spinner />;
  return (
    <>
      <PageHeader title="Settings" subtitle="Organisation preferences, financial calendar and your account." />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card className="p-5">
          <h3 className="mb-4 font-semibold text-navy-900">Organisation</h3>
          <div className="space-y-3">
            <Field label="Name"><Input disabled={!manage} value={f.name || ""} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
            <Field label="Financial year starts in" hint="April gives the Indian April–March financial year (FY2024-25). Used by financial-year grouping and date presets.">
              <Select disabled={!manage} value={f.fiscal_year_start_month || 4} onChange={(e) => setF({ ...f, fiscal_year_start_month: Number(e.target.value) })}>
                {MONTHS.map((m, i) => <option key={m} value={i + 1}>{m}</option>)}
              </Select>
            </Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Currency">
                <Select disabled={!manage} value={f.currency || "INR"} onChange={(e) => setF({ ...f, currency: e.target.value })}>
                  {["INR", "USD", "EUR", "GBP", "AED", "SGD"].map((c) => <option key={c}>{c}</option>)}
                </Select>
              </Field>
              <Field label="Time zone"><Input disabled={!manage} value={f.timezone || ""} onChange={(e) => setF({ ...f, timezone: e.target.value })} /></Field>
            </div>
            <Field label="Data retention (days)" hint="Leave empty to keep all versions indefinitely."><Input disabled={!manage} type="number" value={f.retention_days ?? ""} onChange={(e) => setF({ ...f, retention_days: e.target.value ? Number(e.target.value) : null })} /></Field>
            {manage && <Button loading={save.isPending} onClick={() => save.mutate()}>Save organisation settings</Button>}
          </div>
        </Card>
        <Card className="h-fit p-5">
          <h3 className="mb-4 font-semibold text-navy-900">Change password</h3>
          <div className="space-y-3">
            <Field label="Current password"><Input type="password" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} /></Field>
            <Field label="New password" hint="At least 8 characters"><Input type="password" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} /></Field>
            <Button variant="secondary" loading={chpw.isPending} disabled={pw.new_password.length < 8} onClick={() => chpw.mutate()}>Update password</Button>
          </div>
        </Card>
      </div>
    </>
  );
}

export function ModellingPage() {
  const q = useQuery({ queryKey: ["datasets"], queryFn: () => api<Dataset[]>("/api/datasets") });
  return (
    <>
      <PageHeader title="Data Modelling" subtitle="Joins, relationships and a unified analytical model arrive in Phase 2. Calculated measures are already available in the dashboard builder." />
      <Card className="p-5">
        <div className="mb-3 flex items-center gap-2 font-semibold text-navy-900"><Network className="size-4 text-brand-600" /> Datasets available for modelling</div>
        <div className="flex flex-wrap gap-3">
          {q.data?.map((d) => (
            <Link key={d.id} to={`/workspace/${d.id}`} className="w-56 rounded-lg border border-slate-200 p-3 hover:border-brand-300">
              <div className="font-medium text-navy-900">{d.name}</div>
              <div className="mt-1 text-xs text-slate-500">{d.primary_key.length ? `Key: ${d.primary_key.join(", ")}` : "No primary key set"}</div>
              <div className="mt-2 flex flex-wrap gap-1">{d.columns.filter((c) => c.semantic_type === "identifier" || c.is_primary_key).map((c) => <Badge key={c.name} tone="slate">{c.name}</Badge>)}</div>
            </Link>
          ))}
          {!q.data?.length && <p className="text-sm text-slate-500">Upload datasets first.</p>}
        </div>
        <div className="mt-5 rounded-lg bg-brand-50 p-3 text-sm text-brand-900">
          <Plus className="mr-1 inline size-4" /> Coming in Phase 2: visual join builder (inner, left, right, full outer, union), relationships such as Sales.Customer ID → Customers.Customer ID, group-by, pivot/unpivot and type conversions.
        </div>
      </Card>
    </>
  );
}

export function AIPage() {
  return (
    <>
      <PageHeader title="AI Insights" subtitle="The AI analytics copilot arrives in Phase 3." />
      <Card className="p-6">
        <div className="flex items-start gap-4">
          <div className="rounded-xl bg-navy-900 p-3 text-brand-500"><Bot className="size-6" /></div>
          <div className="max-w-2xl text-sm text-slate-600">
            <p className="font-semibold text-navy-900">Ask questions in plain language, get verified answers.</p>
            <p className="mt-2">The copilot will translate questions like “Compare sales between FY2023-24 and FY2024-25” into the same validated, read-only query specs the dashboard engine already runs. It will show the calculation and source rows behind every number, and never invent figures. Answers can be pinned to dashboards as widgets.</p>
            <p className="mt-2">The query layer it builds on (safe identifier validation, parameterised values and financial-year grouping) is already live in Phase 1.</p>
          </div>
        </div>
      </Card>
    </>
  );
}
