"use client";
import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, tokenStore } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Button, ErrorBox, Field, Input, Select } from "@/components/ui";
import { INDUSTRIES } from "@/lib/constants";



export default function RegisterPage() {
  const [f, setF] = useState({ org_name: "", org_type: "small", industry: "Distribution & Wholesale", full_name: "", email: "", password: "" });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const router = useRouter();
  const { refresh } = useAuth();
  const set = (k: string) => (v: string) => setF((x) => ({ ...x, [k]: v }));

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const r = await api("/auth/register", { body: f });
      tokenStore.set(r.access_token);
      await refresh();
      router.push("/onboarding");
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      <div>
        <h2 className="text-2xl font-semibold tracking-tight text-navy-900">Create your organisation</h2>
        <p className="mt-1 text-sm text-slate-500">Start with the Starter plan. No card required.</p>
      </div>
      <ErrorBox message={error} />
      <Field label="Organisation name"><Input required value={f.org_name} onChange={(e) => set("org_name")(e.target.value)} placeholder="Sharma Traders Pvt Ltd" /></Field>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Size"><Select value={f.org_type} onChange={set("org_type")} options={[{ value: "micro", label: "Micro" }, { value: "small", label: "Small" }, { value: "medium", label: "Medium" }, { value: "enterprise", label: "Enterprise" }]} /></Field>
        <Field label="Industry"><Select value={f.industry} onChange={set("industry")} options={INDUSTRIES} /></Field>
      </div>
      <Field label="Your name"><Input required value={f.full_name} onChange={(e) => set("full_name")(e.target.value)} /></Field>
      <Field label="Work email"><Input type="email" required value={f.email} onChange={(e) => set("email")(e.target.value)} /></Field>
      <Field label="Password" hint="min 8 chars, letters + numbers"><Input type="password" required value={f.password} onChange={(e) => set("password")(e.target.value)} autoComplete="new-password" /></Field>
      <Button className="w-full" size="lg" loading={busy}>Create organisation</Button>
      <p className="text-center text-sm text-slate-500">Already have an account? <Link className="font-medium text-electric-600 hover:underline" href="/login">Sign in</Link></p>
    </form>
  );
}
