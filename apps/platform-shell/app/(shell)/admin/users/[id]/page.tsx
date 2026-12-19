"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { GrantsEditor, type Grants } from "@/components/GrantsEditor";
import { ErrorLine, Loading, Notice, PageHeader } from "@/components/ui";
import { api, when } from "@/lib/api";
import { ROLES } from "@/lib/apps";
import { useApi } from "@/lib/hooks";
import { useSession } from "@/lib/session";
import type { AdminUser } from "@/lib/types";

export default function UserPage() {
  const { id } = useParams<{ id: string }>();
  const { session } = useSession();
  const { data, error, reload } = useApi<AdminUser[]>("/auth/admin/users");
  const user = data?.find((u) => u.id === id);
  const [grants, setGrants] = useState<Grants>({});
  const [profile, setProfile] = useState({ full_name: "", email: "", platform_role: "standard" });
  const [msg, setMsg] = useState<{ tone: "ok" | "bad"; text: string; secret?: string } | null>(null);

  useEffect(() => {
    if (!user) return;
    setGrants(user.grants);
    setProfile({ full_name: user.full_name, email: user.email ?? "", platform_role: user.platform_role });
  }, [user]);

  if (!data) return error ? <ErrorLine message={error} /> : <Loading />;
  if (!user) return <p className="text-sm text-muted">No such user. <Link className="underline" href="/admin/users">Back to users</Link></p>;

  const me = session?.user.id === user.id;
  const iAmSuper = session?.user.platform_role === "super_admin";
  const locked = user.platform_role === "super_admin" && !iAmSuper;
  const run = async (fn: () => Promise<unknown>, ok: string) => {
    setMsg(null);
    try {
      const r = await fn();
      const secret = (r as { temporary_password?: string } | undefined)?.temporary_password;
      setMsg({ tone: "ok", text: ok, secret });
      reload();
    } catch (e) {
      setMsg({ tone: "bad", text: (e as Error).message });
    }
  };
  const changedGrants = Object.fromEntries(
    ["leadpilot", "insight", "dataforge", "workforce", "timemachine"].map((a) => [a, grants[a] ?? null]),
  );

  return (
    <>
      <p className="mb-2 text-sm"><Link className="text-muted underline-offset-2 hover:text-ink hover:underline" href="/admin/users">Users</Link></p>
      <PageHeader title={user.full_name || user.username}
        lead={`${user.username} · ${user.status === "active" ? "Active" : "Disabled"} · last sign-in ${user.must_change_password ? "not yet" : when(user.last_login_at)}`} />
      {msg && (
        <Notice tone={msg.tone}>
          {msg.text}
          {msg.secret && <p className="mt-2 select-all rounded bg-white px-3 py-2 font-medium tracking-wide text-ink">{msg.secret}</p>}
        </Notice>
      )}
      {locked && <Notice tone="warn">Only a Super Administrator can change a Super Administrator.</Notice>}

      <div className="grid gap-8 lg:grid-cols-[3fr_2fr]">
        <section className="space-y-4">
          <h2 className="text-[17px] font-semibold text-ink">Access to applications</h2>
          {user.platform_role === "super_admin" ? (
            <p className="text-sm text-muted">Super Administrators are App admin in every application.</p>
          ) : (
            <>
              <GrantsEditor value={grants} onChange={setGrants} disabled={locked} />
              <button type="button" className="btn-primary" disabled={locked}
                onClick={() => run(() => api(`/auth/admin/users/${user.id}/grants`, { method: "PUT", body: { grants: changedGrants } }), "Access saved. It applies from their next page load.")}>
                Save access
              </button>
            </>
          )}
        </section>

        <section className="space-y-8">
          <form className="panel space-y-4 p-5" onSubmit={(e) => { e.preventDefault(); run(() => api(`/auth/admin/users/${user.id}`, { method: "PATCH", body: { ...profile, email: profile.email || null } }), "Details saved."); }}>
            <h2 className="text-[17px] font-semibold text-ink">Details</h2>
            <div>
              <label htmlFor="d-name" className="field-label">Full name</label>
              <input id="d-name" className="field" disabled={locked} value={profile.full_name} onChange={(e) => setProfile({ ...profile, full_name: e.target.value })} />
            </div>
            <div>
              <label htmlFor="d-email" className="field-label">Email</label>
              <input id="d-email" type="email" className="field" disabled={locked} value={profile.email} onChange={(e) => setProfile({ ...profile, email: e.target.value })} />
            </div>
            <div>
              <label htmlFor="d-role" className="field-label">Platform role</label>
              <select id="d-role" className="field" disabled={locked} value={profile.platform_role} onChange={(e) => setProfile({ ...profile, platform_role: e.target.value })}>
                {ROLES.filter((r) => r.value !== "super_admin" || iAmSuper).map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
              </select>
            </div>
            <button type="submit" className="btn-quiet" disabled={locked}>Save details</button>
          </form>

          <div className="panel space-y-3 p-5">
            <h2 className="text-[17px] font-semibold text-ink">Sign-in</h2>
            <button type="button" className="btn-quiet w-full" disabled={locked}
              onClick={() => run(() => api(`/auth/admin/users/${user.id}/reset-password`, { method: "POST" }), "New one-time password (shown once). They are signed out everywhere:")}>
              Reset password
            </button>
            <button type="button" className="btn-quiet w-full" disabled={locked}
              onClick={() => run(() => api(`/auth/admin/users/${user.id}/revoke-sessions`, { method: "POST" }), "Signed out on every device.")}>
              Sign out everywhere
            </button>
            {!me && (user.status === "active" ? (
              <button type="button" className="btn-danger w-full" disabled={locked}
                onClick={() => confirm(`Disable ${user.username}? They are signed out at once and can't sign in again until re-enabled.`)
                  && run(() => api(`/auth/admin/users/${user.id}`, { method: "PATCH", body: { status: "disabled" } }), "Disabled and signed out.")}>
                Disable account
              </button>
            ) : (
              <button type="button" className="btn-quiet w-full" disabled={locked}
                onClick={() => run(() => api(`/auth/admin/users/${user.id}`, { method: "PATCH", body: { status: "active" } }), "Account enabled.")}>
                Enable account
              </button>
            ))}
          </div>
        </section>
      </div>
    </>
  );
}
