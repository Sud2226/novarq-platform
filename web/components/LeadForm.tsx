"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fromLocalInput, toLocalInput, titleCase } from "@/lib/format";
import { useMembers } from "@/lib/members";
import { PRIORITIES, STAGES, type Lead } from "@/lib/types";
import { ErrorBox } from "./ui";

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
      <div><label className="label">Enquiry title *</label><input className="input" required value={f.title} onChange={set("title")} placeholder="Website redesign enquiry" /></div>
      <div className="grid grid-cols-2 gap-3">
        <div><label className="label">Customer name</label><input className="input" value={f.contact_name} onChange={set("contact_name")} /></div>
        <div><label className="label">Business name</label><input className="input" value={f.business_name} onChange={set("business_name")} /></div>
        <div><label className="label">Email</label><input className="input" type="email" value={f.email} onChange={set("email")} /></div>
        <div><label className="label">Phone</label><input className="input" value={f.phone} onChange={set("phone")} placeholder="+91…" /></div>
        <div><label className="label">Lead source</label><select className="input" value={f.source} onChange={set("source")}>{SOURCES.map((s) => <option key={s}>{s}</option>)}</select></div>
        <div><label className="label">Industry</label><input className="input" value={f.industry} onChange={set("industry")} /></div>
        <div><label className="label">Status</label><select className="input" value={f.status} onChange={set("status")}>{STAGES.map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}</select></div>
        <div><label className="label">Priority</label><select className="input" value={f.priority} onChange={set("priority")}>{PRIORITIES.map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}</select></div>
        <div><label className="label">Estimated value (₹)</label><input className="input" type="number" min={0} value={f.estimated_value} onChange={set("estimated_value")} /></div>
        <div><label className="label">Budget range</label><input className="input" value={f.budget_range} onChange={set("budget_range")} placeholder="₹50k–75k" /></div>
        <div><label className="label">Assigned salesperson</label>
          <select className="input" value={f.assigned_to} onChange={set("assigned_to")} disabled={!can("manager")}>
            {members.map((m) => <option key={m.user_id} value={m.user_id}>{m.full_name}</option>)}
          </select>
        </div>
        <div><label className="label">Next follow-up</label><input className="input" type="datetime-local" value={f.next_follow_up_at} onChange={set("next_follow_up_at")} /></div>
      </div>
      <div><label className="label">Requirement</label><textarea className="input min-h-20" value={f.requirement} onChange={set("requirement")} /></div>
      {lead && f.status === "lost" && <div><label className="label">Loss reason</label><input className="input" value={f.lost_reason} onChange={set("lost_reason")} /></div>}
      <div className="flex justify-end gap-2 pt-1"><button className="btn-primary" disabled={busy}>{busy ? "Saving…" : lead ? "Save changes" : "Create lead"}</button></div>
    </form>
  );
}
