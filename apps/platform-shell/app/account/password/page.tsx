"use client";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ErrorLine } from "@/components/ui";
import { api } from "@/lib/api";
import { useQueryParam } from "@/lib/hooks";
import { go, safeNext } from "@/lib/next";
import { useSession } from "@/lib/session";

export default function ChangePasswordPage() {
  const { session, loading, reload } = useSession();
  const router = useRouter();
  const next = safeNext(useQueryParam("next"));
  const [current, setCurrent] = useState("");
  const [fresh, setFresh] = useState("");
  const [repeat, setRepeat] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!loading && !session) router.replace(`/login?next=${encodeURIComponent("/account/password")}`);
  }, [loading, session, router]);

  const forced = session?.must_change_password;
  const mismatch = repeat.length > 0 && fresh !== repeat;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (fresh !== repeat) return;
    setBusy(true);
    setError(null);
    try {
      await api("/auth/password", { body: { current_password: current, new_password: fresh } });
      await reload();
      go(forced ? next : "/account", router);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  if (loading || !session) return <div className="flex h-screen items-center justify-center text-sm text-muted">Loading…</div>;

  return (
    <div className="flex min-h-screen items-center justify-center px-6 py-16">
      <form onSubmit={submit} className="w-full max-w-sm">
        <p className="mb-8 text-[17px] font-semibold text-ink">NOVARQ</p>
        <h1 className="text-2xl font-semibold tracking-tight text-ink">{forced ? "Choose your own password" : "Change password"}</h1>
        <p className="mt-1.5 text-[15px] leading-relaxed text-muted">
          {forced
            ? "You signed in with a one-time password. Choose a new one to continue. Other devices will be signed out."
            : "Other devices signed in to your account will be signed out."}
        </p>
        <div className="mt-8 space-y-5">
          <div>
            <label htmlFor="current" className="field-label">{forced ? "One-time password" : "Current password"}</label>
            <input id="current" type="password" className="field" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} required />
          </div>
          <div>
            <label htmlFor="fresh" className="field-label">New password</label>
            <input id="fresh" type="password" className="field" autoComplete="new-password" minLength={12} value={fresh}
              onChange={(e) => setFresh(e.target.value)} aria-describedby="fresh-hint" required />
            <p id="fresh-hint" className="mt-1.5 text-sm text-muted">At least 12 characters. A short phrase is easier to remember.</p>
          </div>
          <div>
            <label htmlFor="repeat" className="field-label">New password again</label>
            <input id="repeat" type="password" className="field" autoComplete="new-password" value={repeat}
              onChange={(e) => setRepeat(e.target.value)} aria-invalid={mismatch} required />
            {mismatch && <p className="mt-1.5 text-sm text-bad">The two new passwords don't match.</p>}
          </div>
        </div>
        <ErrorLine message={error} />
        <button type="submit" className="btn-primary mt-7 w-full py-2.5" disabled={busy || !current || fresh.length < 12 || fresh !== repeat}>
          {busy ? "Saving…" : "Save password"}
        </button>
        {!forced && <button type="button" onClick={() => router.push("/account")} className="btn-quiet mt-3 w-full">Cancel</button>}
      </form>
    </div>
  );
}
