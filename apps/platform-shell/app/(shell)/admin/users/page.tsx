"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { GrantsEditor, type Grants } from "@/components/GrantsEditor";
import { AppMark, ErrorLine, Loading, Notice, PageHeader } from "@/components/ui";
import { api, when } from "@/lib/api";
import { ROLES, levelLabel, roleLabel } from "@/lib/apps";
import { useApi } from "@/lib/hooks";
import { useSession } from "@/lib/session";
import type { AdminUser } from "@/lib/types";

function NewUser({ onDone }: { onDone: (u: AdminUser & { temporary_password: string }) => void }) {
  const { session } = useSession();
  const [form, setForm] = useState({ username: "", full_name: "", email: "", platform_role: "standard" });
  const [grants, setGrants] = useState<Grants>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const roles = ROLES.filter((r) => r.value !== "super_admin" || session?.user.platform_role === "super_admin");

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const u = await api<AdminUser & { temporary_password: string }>("/auth/admin/users", {
        body: { ...form, username: form.username.trim().toLowerCase(), email: form.email || null, grants },
      });
      onDone(u);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="panel mb-8 space-y-5 p-6">
      <h2 className="text-[17px] font-semibold text-ink">Add a user</h2>
      <div className="grid gap-5 sm:grid-cols-2">
        <div>
          <label htmlFor="u-username" className="field-label">Username</label>
          <input id="u-username" className="field" required pattern="[a-z0-9][a-z0-9._\-]{1,63}" autoCapitalize="none"
            value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} aria-describedby="u-username-hint" />
          <p id="u-username-hint" className="mt-1.5 text-sm text-muted">Lower-case letters, digits, dots, dashes.</p>
        </div>
        <div>
          <label htmlFor="u-name" className="field-label">Full name</label>
          <input id="u-name" className="field" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
        </div>
        <div>
          <label htmlFor="u-email" className="field-label">Email (optional)</label>
          <input id="u-email" type="email" className="field" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
        </div>
        <div>
          <label htmlFor="u-role" className="field-label">Platform role</label>
          <select id="u-role" className="field" value={form.platform_role} onChange={(e) => setForm({ ...form, platform_role: e.target.value })}>
            {roles.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
          </select>
          <p className="mt-1.5 text-sm text-muted">{ROLES.find((r) => r.value === form.platform_role)?.hint}</p>
        </div>
      </div>
      <div>
        <p className="field-label">Access to applications</p>
        <GrantsEditor value={grants} onChange={setGrants} />
      </div>
      <ErrorLine message={error} />
      <button type="submit" className="btn-primary" disabled={busy || !form.username}>{busy ? "Adding…" : "Add user"}</button>
    </form>
  );
}

export default function UsersPage() {
  const { data, error, loading, reload } = useApi<AdminUser[]>("/auth/admin/users");
  const [adding, setAdding] = useState(false);
  const [created, setCreated] = useState<{ username: string; password: string } | null>(null);
  useEffect(() => {
    if (new URLSearchParams(window.location.search).get("new") === "1") setAdding(true);
  }, []);

  return (
    <>
      <PageHeader title="Users" lead="Who can sign in, and which applications each person can open."
        actions={!adding && <button type="button" className="btn-primary" onClick={() => { setAdding(true); setCreated(null); }}>Add a user</button>} />
      {created && (
        <Notice tone="ok">
          <p><span className="font-medium">{created.username}</span> was added. Give them this one-time password; it is shown only once:</p>
          <p className="mt-2 select-all rounded bg-white px-3 py-2 font-medium tracking-wide text-ink">{created.password}</p>
          <p className="mt-2 text-muted">They will choose their own password when they first sign in.</p>
        </Notice>
      )}
      {adding && <NewUser onDone={(u) => { setAdding(false); setCreated({ username: u.username, password: u.temporary_password }); reload(); }} />}

      {loading && !data ? <Loading /> : <ErrorLine message={error} />}
      {data && (
        <div className="panel overflow-x-auto">
          <table className="w-full min-w-[720px]">
            <thead className="border-b border-line">
              <tr><th className="th">User</th><th className="th">Platform role</th><th className="th">Applications</th><th className="th">Last sign-in</th></tr>
            </thead>
            <tbody className="divide-y divide-line">
              {data.map((u) => (
                <tr key={u.id} className={u.status === "disabled" ? "opacity-60" : ""}>
                  <td className="td">
                    <Link href={`/admin/users/${u.id}`} className="font-medium text-ink underline-offset-2 hover:underline">{u.full_name || u.username}</Link>
                    <p className="text-muted">{u.username}{u.status === "disabled" ? " (disabled)" : ""}</p>
                  </td>
                  <td className="td text-slate">{roleLabel(u.platform_role)}</td>
                  <td className="td">
                    {u.platform_role === "super_admin" ? <span className="text-muted">All, as App admin</span> : (
                      <ul className="flex flex-wrap gap-1.5">
                        {Object.entries(u.grants).map(([app, level]) => (
                          <li key={app} title={levelLabel(level)} className="flex items-center gap-1.5 rounded border border-line px-1.5 py-0.5 text-xs text-slate">
                            <AppMark slug={app} size={16} />{levelLabel(level)}
                          </li>
                        ))}
                        {Object.keys(u.grants).length === 0 && <li className="text-muted">None</li>}
                      </ul>
                    )}
                  </td>
                  <td className="td whitespace-nowrap text-muted">{u.must_change_password ? "Not yet" : when(u.last_login_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
