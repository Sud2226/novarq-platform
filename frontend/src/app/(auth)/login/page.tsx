"use client";
import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, tokenStore } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Button, ErrorBox, Field, Input } from "@/components/ui";

export default function LoginPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const router = useRouter();
  const { refresh } = useAuth();

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const r = await api("/auth/login", { body: { email, password } });
      tokenStore.set(r.access_token);
      await refresh();
      router.push(r.organisation.onboarded ? "/dashboard" : "/onboarding");
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-5">
      <div>
        <h2 className="text-2xl font-semibold tracking-tight text-navy-900">Sign in</h2>
        <p className="mt-1 text-sm text-slate-500">Welcome back to your digital workforce.</p>
      </div>
      <ErrorBox message={error} />
      <Field label="Work email"><Input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@company.com" autoComplete="email" /></Field>
      <Field label="Password"><Input type="password" required value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" /></Field>
      <Button className="w-full" size="lg" loading={busy}>Sign in</Button>
      <p className="text-center text-sm text-slate-500">New to NOVARQ? <Link className="font-medium text-electric-600 hover:underline" href="/register">Create your organisation</Link></p>
    </form>
  );
}
