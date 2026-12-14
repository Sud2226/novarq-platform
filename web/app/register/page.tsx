"use client";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { AuthCard } from "@/components/AuthCard";
import { ErrorBox } from "@/components/ui";
import { useAuth } from "@/lib/auth";

function RegisterForm() {
  const { register } = useAuth();
  const router = useRouter();
  const invite = useSearchParams().get("invite") || "";
  const [f, setF] = useState({ full_name: "", email: "", password: "", workspace_name: "", invite_token: invite });
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [joining, setJoining] = useState(!!invite);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value });
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await register({ full_name: f.full_name, email: f.email, password: f.password, workspace_name: f.workspace_name || undefined, invite_token: joining ? f.invite_token.trim() : undefined });
      router.replace("/dashboard");
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <AuthCard title={joining ? "Join your team" : "Create your workspace"} footer={<>Have an account? <Link className="font-medium text-brand-600" href="/login">Sign in</Link></>}>
      <form onSubmit={submit} className="space-y-3">
        <ErrorBox error={err} />
        <div><label className="label">Full name</label><input className="input" required value={f.full_name} onChange={set("full_name")} /></div>
        <div><label className="label">Work email</label><input className="input" type="email" required value={f.email} onChange={set("email")} /></div>
        <div><label className="label">Password (8+ characters)</label><input className="input" type="password" minLength={8} required value={f.password} onChange={set("password")} /></div>
        {joining ? (
          <div><label className="label">Invitation code</label><input className="input font-mono text-xs" required value={f.invite_token} onChange={set("invite_token")} /></div>
        ) : (
          <div><label className="label">Business name</label><input className="input" placeholder="e.g. Bloom Digital" value={f.workspace_name} onChange={set("workspace_name")} /></div>
        )}
        <button className="btn-primary w-full" disabled={busy}>{busy ? "Creating…" : joining ? "Join workspace" : "Create workspace"}</button>
        <button type="button" className="w-full text-xs text-slate-500 hover:text-slate-800" onClick={() => setJoining(!joining)}>{joining ? "Create a new workspace instead" : "I have an invitation code"}</button>
      </form>
    </AuthCard>
  );
}

export default function RegisterPage() {
  return <Suspense><RegisterForm /></Suspense>;
}
