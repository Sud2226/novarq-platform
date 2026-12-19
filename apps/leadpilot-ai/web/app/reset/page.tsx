"use client";
import Link from "next/link";
import { useState } from "react";
import { AuthCard } from "@/components/AuthCard";
import { ErrorBox } from "@/components/ui";
import { api } from "@/lib/api";

export default function ResetPage() {
  const [email, setEmail] = useState("");
  const [token, setToken] = useState("");
  const [pw, setPw] = useState("");
  const [step, setStep] = useState<"request" | "confirm" | "done">("request");
  const [err, setErr] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const request = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    try {
      const r = await api<{ detail: string; dev_reset_token?: string }>("/auth/password-reset/request", { body: { email }, auth: false });
      setNote(r.detail + (r.dev_reset_token ? " (Development mode: the reset code has been filled in for you.)" : ""));
      if (r.dev_reset_token) setToken(r.dev_reset_token);
      setStep("confirm");
    } catch (e) { setErr((e as Error).message); }
  };
  const confirm = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    try {
      await api("/auth/password-reset/confirm", { body: { token: token.trim(), new_password: pw }, auth: false });
      setStep("done");
    } catch (e) { setErr((e as Error).message); }
  };
  return (
    <AuthCard title="Reset your password" footer={<Link className="font-medium text-brand-600" href="/login">Back to sign in</Link>}>
      <ErrorBox error={err} />
      {step === "request" && (
        <form onSubmit={request} className="space-y-3">
          <div><label className="label">Email</label><input className="input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></div>
          <button className="btn-primary w-full">Send reset code</button>
        </form>
      )}
      {step === "confirm" && (
        <form onSubmit={confirm} className="space-y-3">
          {note && <p className="text-sm text-slate-600">{note}</p>}
          <div><label className="label">Reset code</label><input className="input font-mono text-xs" required value={token} onChange={(e) => setToken(e.target.value)} /></div>
          <div><label className="label">New password</label><input className="input" type="password" minLength={8} required value={pw} onChange={(e) => setPw(e.target.value)} /></div>
          <button className="btn-primary w-full">Set new password</button>
        </form>
      )}
      {step === "done" && <p className="text-sm text-emerald-700">Password updated. All other sessions were signed out. <Link href="/login" className="font-medium underline">Sign in</Link></p>}
    </AuthCard>
  );
}
