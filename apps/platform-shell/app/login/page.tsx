"use client";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AppMark, ErrorLine } from "@/components/ui";
import { useQueryParam } from "@/lib/hooks";
import { go, safeNext } from "@/lib/next";
import { useSession } from "@/lib/session";

const APPS = [
  ["leadpilot", "LeadPilot AI"],
  ["insight", "NOVARQ Insight"],
  ["dataforge", "NOVARQ DataForge"],
  ["workforce", "NOVARQ AI Workforce"],
  ["timemachine", "Time Machine India"],
];

export default function LoginPage() {
  const { session, loading, login } = useSession();
  const router = useRouter();
  const next = safeNext(useQueryParam("next"));
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!loading && session) {
      if (session.must_change_password) router.replace(`/account/password?next=${encodeURIComponent(next)}`);
      else go(next, router);
    }
  }, [loading, session, next, router]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(username.trim(), password);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  return (
    <div className="grid min-h-screen lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
      <section className="hidden flex-col justify-between bg-ink px-12 py-12 text-white lg:flex">
        <p className="text-[17px] font-semibold tracking-tight">NOVARQ</p>
        <div>
          <p className="max-w-sm text-[34px] font-semibold leading-[1.15] tracking-tight">Five applications. One sign-in.</p>
          <ul className="mt-10 space-y-3">
            {APPS.map(([slug, name]) => (
              <li key={slug} className="flex items-center gap-3 text-white/85">
                <AppMark slug={slug} size={30} />
                <span className="text-[15px]">{name}</span>
              </li>
            ))}
          </ul>
        </div>
        <p className="text-sm text-white/50">Access to each application is set by your administrator.</p>
      </section>

      <section className="flex items-center justify-center px-6 py-16">
        <form onSubmit={submit} className="w-full max-w-sm" noValidate>
          <p className="mb-8 text-[17px] font-semibold text-ink lg:hidden">NOVARQ</p>
          <h1 className="text-2xl font-semibold tracking-tight text-ink">Sign in</h1>
          <p className="mt-1.5 text-[15px] text-muted">Use the username your administrator gave you.</p>
          <div className="mt-8 space-y-5">
            <div>
              <label htmlFor="username" className="field-label">Username</label>
              <input id="username" className="field" autoComplete="username" autoCapitalize="none" spellCheck={false}
                value={username} onChange={(e) => setUsername(e.target.value)} required autoFocus />
            </div>
            <div>
              <label htmlFor="password" className="field-label">Password</label>
              <input id="password" type="password" className="field" autoComplete="current-password"
                value={password} onChange={(e) => setPassword(e.target.value)} required />
            </div>
          </div>
          <ErrorLine message={error} />
          <button type="submit" className="btn-primary mt-7 w-full py-2.5" disabled={busy || !username || !password}>
            {busy ? "Signing in…" : "Sign in"}
          </button>
          <p className="mt-6 text-sm text-muted">Forgotten your password? Ask an administrator to reset it.</p>
        </form>
      </section>
    </div>
  );
}
