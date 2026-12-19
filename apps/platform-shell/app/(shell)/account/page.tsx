"use client";
import Link from "next/link";
import { useState } from "react";
import { AppMark, ErrorLine, Notice, PageHeader } from "@/components/ui";
import { api } from "@/lib/api";
import { levelLabel, roleLabel } from "@/lib/apps";
import { useSession } from "@/lib/session";

export default function AccountPage() {
  const { session, reload } = useSession();
  const [name, setName] = useState(session?.user.full_name ?? "");
  const [email, setEmail] = useState(session?.user.email ?? "");
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (!session) return null;

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSaved(false);
    try {
      await api("/auth/me/profile", { method: "PATCH", body: { full_name: name, email: email || null } });
      await reload();
      setSaved(true);
    } catch (err) {
      setError((err as Error).message);
    }
  };

  return (
    <>
      <PageHeader title="Account settings" lead={`Signed in as ${session.user.username} · ${roleLabel(session.user.platform_role)}`} />
      {saved && <Notice tone="ok">Profile saved.</Notice>}

      <div className="grid gap-8 lg:grid-cols-2">
        <form onSubmit={save} className="panel space-y-5 p-6">
          <h2 className="text-[17px] font-semibold text-ink">Profile</h2>
          <div>
            <label htmlFor="name" className="field-label">Full name</label>
            <input id="name" className="field" value={name} onChange={(e) => setName(e.target.value)} maxLength={200} />
          </div>
          <div>
            <label htmlFor="email" className="field-label">Email</label>
            <input id="email" type="email" className="field" value={email} onChange={(e) => setEmail(e.target.value)} />
          </div>
          <ErrorLine message={error} />
          <button type="submit" className="btn-primary">Save profile</button>
        </form>

        <div className="space-y-8">
          <section className="panel p-6">
            <h2 className="text-[17px] font-semibold text-ink">Password</h2>
            <p className="mt-1.5 text-sm text-muted">Changing it signs you out on your other devices.</p>
            <Link href="/account/password" className="btn-quiet mt-4">Change password</Link>
          </section>
          <section className="panel p-6">
            <h2 className="text-[17px] font-semibold text-ink">Your access</h2>
            <ul className="mt-4 space-y-3">
              {session.access.map((a) => (
                <li key={a.app} className="flex items-center gap-3 text-sm">
                  <AppMark slug={a.app} size={28} />
                  <span className="flex-1 text-ink">{a.name}</span>
                  <span className="text-muted">{levelLabel(a.level)}</span>
                </li>
              ))}
              {session.access.length === 0 && <li className="text-sm text-muted">No applications yet.</li>}
            </ul>
          </section>
        </div>
      </div>
    </>
  );
}
