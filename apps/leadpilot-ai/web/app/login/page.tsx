"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { AuthCard } from "@/components/AuthCard";
import { ErrorBox } from "@/components/ui";
import { useAuth } from "@/lib/auth";

export default function LoginPage() {
  const { login } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await login(email, password);
      router.replace("/dashboard");
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <AuthCard title="Sign in to LeadPilot" footer={<>New here? <Link className="font-medium text-brand-600" href="/register">Create a workspace</Link></>}>
      <form onSubmit={submit} className="space-y-3">
        <ErrorBox error={err} />
        <div><label className="label">Email</label><input className="input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" /></div>
        <div><label className="label">Password</label><input className="input" type="password" required value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" /></div>
        <button className="btn-primary w-full" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
        <div className="flex justify-between text-xs text-slate-500">
          <Link href="/reset" className="hover:text-slate-800">Forgot password?</Link>
          <button type="button" className="hover:text-slate-800" onClick={() => { setEmail("owner@demo.leadpilot.app"); setPassword("demo1234"); }}>Use demo account</button>
        </div>
      </form>
    </AuthCard>
  );
}
