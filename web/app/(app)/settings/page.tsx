"use client";
import { useState } from "react";
import { ErrorBox, PageHeader } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { titleCase } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { Member, Role } from "@/lib/types";

const ROLE_HELP: Record<Role, string> = { owner: "Workspace administration", admin: "Manage CRM and members", manager: "View and manage team pipeline", rep: "Manage assigned leads" };

export default function Settings() {
  const { workspace, can, role, switchWorkspace } = useAuth();
  const members = useApi<Member[]>(workspace ? `/workspaces/${workspace.id}/members` : null);
  const [email, setEmail] = useState("");
  const [newRole, setNewRole] = useState<Role>("rep");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [wsName, setWsName] = useState("");

  const invite = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null); setMsg(null);
    try {
      const r = await api<{ status: string; invite_token: string | null }>(`/workspaces/${workspace!.id}/members`, { body: { email, role: newRole } });
      setMsg(r.status === "added" ? `${email} already had an account and was added.` : `Invitation created. Share this sign-up link: ${window.location.origin}/register?invite=${r.invite_token}`);
      setEmail("");
      members.reload();
    } catch (e) { setErr((e as Error).message); }
  };
  const changeRole = async (m: Member, r: Role) => {
    setErr(null);
    try { await api(`/workspaces/${workspace!.id}/members/${m.id}`, { method: "PATCH", body: { role: r } }); members.reload(); }
    catch (e) { setErr((e as Error).message); }
  };
  const createWs = async (e: React.FormEvent) => {
    e.preventDefault();
    const w = await api<{ id: string }>("/workspaces", { body: { name: wsName } });
    switchWorkspace(w.id);
  };

  return (
    <>
      <PageHeader title="Settings" subtitle={`${workspace?.name} · your role: ${role && titleCase(role)}`} />
      <ErrorBox error={err} />
      <section className="card mb-4 p-5">
        <h2 className="mb-3 text-sm font-semibold">Team members</h2>
        <table className="w-full text-sm">
          <tbody>{members.data?.map((m) => (
            <tr key={m.id} className="border-t border-slate-100">
              <td className="td"><div className="font-medium">{m.full_name}</div><div className="text-xs text-slate-500">{m.email}</div></td>
              <td className="td text-right">
                {can("admin") ? (
                  <select className="input w-auto py-1 text-xs" value={m.role} onChange={(e) => changeRole(m, e.target.value as Role)}>
                    {(["owner", "admin", "manager", "rep"] as Role[]).map((r) => <option key={r} value={r}>{titleCase(r)}</option>)}
                  </select>
                ) : <span className="text-xs">{titleCase(m.role)}</span>}
              </td>
            </tr>))}</tbody>
        </table>
        <ul className="mt-3 grid grid-cols-2 gap-1 text-xs text-slate-500 md:grid-cols-4">{(Object.keys(ROLE_HELP) as Role[]).map((r) => <li key={r}><b>{titleCase(r)}</b>: {ROLE_HELP[r]}</li>)}</ul>
      </section>
      {can("admin") && (
        <section className="card mb-4 p-5">
          <h2 className="mb-3 text-sm font-semibold">Invite a member</h2>
          <form onSubmit={invite} className="flex flex-wrap gap-2">
            <input className="input max-w-xs" type="email" required placeholder="colleague@company.com" value={email} onChange={(e) => setEmail(e.target.value)} />
            <select className="input w-auto" value={newRole} onChange={(e) => setNewRole(e.target.value as Role)}>{(["rep", "manager", "admin"] as Role[]).map((r) => <option key={r} value={r}>{titleCase(r)}</option>)}</select>
            <button className="btn-primary">Invite</button>
          </form>
          {msg && <p className="mt-3 break-all rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800">{msg}</p>}
          <p className="mt-2 text-xs text-slate-400">Email delivery is not connected yet, so share the link yourself.</p>
        </section>
      )}
      <section className="card p-5">
        <h2 className="mb-3 text-sm font-semibold">Create another workspace</h2>
        <form onSubmit={createWs} className="flex gap-2"><input className="input max-w-xs" required placeholder="Workspace name" value={wsName} onChange={(e) => setWsName(e.target.value)} /><button className="btn-secondary">Create</button></form>
      </section>
    </>
  );
}
