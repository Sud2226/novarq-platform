"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { CheckCircle2 } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useApi } from "@/lib/hooks";
import { INDUSTRIES, ORG_TYPES } from "@/lib/constants";
import { Button, Card, ErrorBox, Field, Input, Select, Textarea, useToast } from "@/components/ui";
import { Logo } from "@/components/layout/logo";
import { cn } from "@/lib/utils";

export default function Onboarding() {
  const { me, refresh } = useAuth();
  const router = useRouter();
  const toast = useToast();
  const [step, setStep] = useState(0);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [org, setOrg] = useState({ name: me?.organisation.name || "", org_type: me?.organisation.org_type || "small", industry: me?.organisation.industry || "Other", gstin: me?.organisation.gstin || "", address: "" });
  const { data: templates } = useApi<any[]>("/templates");
  const [picked, setPicked] = useState<string[]>(["invoice_automation", "lead_automation", "daily_mis"]);

  async function saveProfile() {
    setBusy(true); setErr(null);
    try {
      await api("/org", { method: "PATCH", body: { ...org, gstin: org.gstin || null } });
      setStep(1);
    } catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  }

  async function finish() {
    setBusy(true); setErr(null);
    try {
      for (const k of picked) await api("/workflows/from-template", { body: { template_key: k } });
      await api("/org", { method: "PATCH", body: { onboarded: true } });
      await refresh();
      toast(`Workspace ready with ${picked.length} automation(s)`);
      router.push("/dashboard");
    } catch (e: any) { setErr(e.message); setBusy(false); }
  }

  return (
    <div className="min-h-screen bg-slate-50">
      <div className="border-b bg-white px-8 py-4"><Logo /></div>
      <div className="mx-auto max-w-3xl px-4 py-10">
        <div className="mb-8 flex items-center gap-3">
          {["Company profile", "Starter automations"].map((s, i) => (
            <div key={s} className="flex items-center gap-2">
              <div className={cn("flex h-7 w-7 items-center justify-center rounded-full text-xs font-semibold", i <= step ? "bg-electric-500 text-white" : "bg-slate-200 text-slate-500")}>{i + 1}</div>
              <span className={cn("text-sm", i === step ? "font-medium text-navy-900" : "text-slate-500")}>{s}</span>
              {i === 0 && <div className="mx-2 h-px w-10 bg-slate-300" />}
            </div>
          ))}
        </div>
        <ErrorBox message={err} />
        {step === 0 && (
          <Card className="mt-4 p-6">
            <h2 className="text-lg font-semibold text-navy-900">Tell us about your business</h2>
            <p className="mb-5 text-sm text-slate-500">This configures departments, approval policies and templates for your organisation.</p>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Organisation name" className="sm:col-span-2"><Input value={org.name} onChange={(e) => setOrg({ ...org, name: e.target.value })} /></Field>
              <Field label="Organisation type"><Select value={org.org_type} onChange={(v) => setOrg({ ...org, org_type: v })} options={ORG_TYPES} /></Field>
              <Field label="Industry"><Select value={org.industry} onChange={(v) => setOrg({ ...org, industry: v })} options={INDUSTRIES} /></Field>
              <Field label="GSTIN" hint="optional, checksum validated"><Input value={org.gstin} onChange={(e) => setOrg({ ...org, gstin: e.target.value.toUpperCase() })} placeholder="27AAPCS5678Q1Z2" maxLength={15} /></Field>
              <Field label="Address" className="sm:col-span-2"><Textarea value={org.address} onChange={(e) => setOrg({ ...org, address: e.target.value })} /></Field>
            </div>
            <div className="mt-6 flex justify-end"><Button onClick={saveProfile} loading={busy}>Continue</Button></div>
          </Card>
        )}
        {step === 1 && (
          <Card className="mt-4 p-6">
            <h2 className="text-lg font-semibold text-navy-900">Deploy your first digital employees</h2>
            <p className="mb-5 text-sm text-slate-500">Each template creates a workflow (as a draft) and the digital employee that runs it. You can change everything later.</p>
            <div className="grid gap-3 sm:grid-cols-2">
              {(templates || []).map((t) => {
                const on = picked.includes(t.key);
                return (
                  <button key={t.key} onClick={() => setPicked(on ? picked.filter((x) => x !== t.key) : [...picked, t.key])}
                    className={cn("rounded-xl border p-4 text-left transition", on ? "border-electric-500 bg-electric-50/50 ring-2 ring-electric-500/20" : "border-slate-200 hover:border-slate-300")}>
                    <div className="flex items-start justify-between gap-2">
                      <p className="text-sm font-semibold text-navy-900">{t.name}</p>
                      {on && <CheckCircle2 className="h-4 w-4 text-electric-500" />}
                    </div>
                    <p className="mt-0.5 text-[11px] font-medium uppercase tracking-wide text-electric-600">{t.industry}{t.demo ? " · end-to-end demo" : ""}</p>
                    <p className="mt-2 line-clamp-3 text-xs text-slate-500">{t.description}</p>
                  </button>
                );
              })}
            </div>
            <div className="mt-6 flex justify-between">
              <Button variant="ghost" onClick={() => setStep(0)}>Back</Button>
              <Button onClick={finish} loading={busy}>Finish setup</Button>
            </div>
          </Card>
        )}
      </div>
    </div>
  );
}
