"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fromLocalInput, toLocalInput, titleCase } from "@/lib/format";
import { useMembers } from "@/lib/members";
import { PRIORITIES, STAGES, type Lead } from "@/lib/types";
import { DuePresets, ErrorBox } from "./ui";

const Section = ({ title, hint, children }: { title: string; hint: string; children: React.ReactNode }) => (
  <fieldset className="rounded-lg border border-slate-200 p-3">
    <legend className="px-1 text-xs font-semibold uppercase tracking-wide text-slate-500">{title}</legend>
    <p className="-mt-1 mb-2 text-xs text-slate-400">{hint}</p>
    {children}
  </fieldset>
);

const SOURCES = ["Website", "Referral", "Instagram", "LinkedIn", "WhatsApp", "Phone", "Walk-in", "Event", "Inbound", "Other"];

export function LeadForm({ lead, onSaved }: { lead?: Lead; onSaved: (l: Lead) => void }) {
  const { user, can } = useAuth();
  const members = useMembers();
  const [f, setF] = useState({
    title: lead?.title ?? "", contact_name: lead?.contact?.name ?? "", business_name: lead?.contact?.company ?? "",
    email: lead?.contact?.email ?? "", phone: lead?.contact?.phone ?? "", source: lead?.source ?? "Website",
    industry: lead?.industry ?? "", requirement: lead?.requirement ?? "", budget_range: lead?.budget_range ?? "",
    status: lead?.status ?? "new", priority: lead?.priority ?? "medium", assigned_to: lead?.assigned_to ?? user?.id ?? "",
    estimated_value: lead?.estimated_value ? String(Number(lead.estimated_value)) : "", next_follow_up_at: toLocalInput(lead?.next_follow_up_at),
    lost_reason: lead?.lost_reason ?? "",
  });
  const [err, setErr] = useState<string | null>(null);
  const [warn, setWarn] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value });

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    const body: Record<string, unknown> = {
      ...f,
      email: f.email || null, phone: f.phone || null, industry: f.industry || null, requirement: f.requirement || null,
      budget_range: f.budget_range || null, contact_name: f.contact_name || null, business_name: f.business_name || null,
      estimated_value: f.estimated_value ? Number(f.estimated_value) : null, next_follow_up_at: fromLocalInput(f.next_follow_up_at),
      assigned_to: f.assigned_to || null, lost_reason: f.lost_reason || null,
    };
    if (!lead) delete body.lost_reason;
    try {
      const saved = lead ? await api<Lead>(`/leads/${lead.id}`, { method: "PATCH", body }) : await api<Lead>("/leads", { body });
      if (!lead && saved.duplicate_of.length) setWarn(`Saved. Possible duplicate of ${saved.duplicate_of.length} existing lead(s) with the same email or phone.`);
      onSaved(saved);
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="space-y-3">
      <ErrorBox error={err} />
      {warn && <div className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">{warn}</div>}
      <div><label className="label">What do they want? *</label><input className="input" required value={f.title} onChange={set("title")} placeholder="e.g. Website redesign for Rao Studio" /><p className="mt-1 text-xs text-slate-400">A short name for this enquiry. You will see it in lists and the pipeline.</p></div>
      <Section title="Who is it?" hint="Fill in what you know. Email or phone lets us warn you about duplicates.">
        <div className="grid grid-cols-2 gap-3">
          <div><label className="label">Contact person</label><input className="input" value={f.contact_name} onChange={set("contact_name")} placeholder="Asha Rao" /></div>
          <div><label className="label">Business name</label><input className="input" value={f.business_name} onChange={set("business_name")} placeholder="Rao Studio" /></div>
          <div><label className="label">Email</label><input className="input" type="email" value={f.email} onChange={set("email")} placeholder="name@company.com" /></div>
          <div><label className="label">Phone</label><input className="input" value={f.phone} onChange={set("phone")} placeholder="+91…" /></div>
          <div><label className="label">Where did they find you?</label><select className="input" value={f.source} onChange={set("source")}>{SOURCES.map((s) => <option key={s}>{s}</option>)}</select></div>
          <div><label className="label">Industry</label><input className="input" value={f.industry} onChange={set("industry")} placeholder="Restaurant, retail…" /></div>
        </div>
      </Section>
      <Section title="How hot is it?" hint="Status is how far along they are. Priority is how urgently you should act.">
        <div className="grid grid-cols-2 gap-3">
          <div><label className="label">Status</label><select className="input" value={f.status} onChange={set("status")}>{STAGES.map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}</select></div>
          <div><label className="label">Priority</label><select className="input" value={f.priority} onChange={set("priority")}>{PRIORITIES.map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}</select></div>
          <div><label className="label">Estimated value (₹)</label><input className="input" type="number" min={0} value={f.estimated_value} onChange={set("estimated_value")} placeholder="50000" /></div>
          <div><label className="label">Their budget</label><input className="input" value={f.budget_range} onChange={set("budget_range")} placeholder="₹50k–75k" /></div>
        </div>
        <div className="mt-3"><label className="label">What do they need?</label><textarea className="input min-h-16" value={f.requirement} onChange={set("requirement")} placeholder="Notes from the first conversation" /></div>
      </Section>
      <Section title="What happens next?" hint="Set a follow-up date and you will get a reminder. Leads without one are easy to forget.">
        <div className="grid grid-cols-2 gap-3">
          <div><label className="label">Owner</label>
            <select className="input" value={f.assigned_to} onChange={set("assigned_to")} disabled={!can("manager")} title={can("manager") ? undefined : "Only managers can reassign leads"}>
              {members.map((m) => <option key={m.user_id} value={m.user_id}>{m.full_name}</option>)}
            </select>
          </div>
          <div><label className="label">Next follow-up</label><input className="input" type="datetime-local" value={f.next_follow_up_at} onChange={set("next_follow_up_at")} /><DuePresets value={f.next_follow_up_at} onChange={(v) => setF({ ...f, next_follow_up_at: v })} /></div>
        </div>
      </Section>
      {lead && f.status === "lost" && <div><label className="label">Loss reason</label><input className="input" value={f.lost_reason} onChange={set("lost_reason")} /></div>}
      <div className="flex justify-end gap-2 pt-1"><button className="btn-primary" disabled={busy}>{busy ? "Saving…" : lead ? "Save changes" : "Create lead"}</button></div>
    </form>
  );
}
