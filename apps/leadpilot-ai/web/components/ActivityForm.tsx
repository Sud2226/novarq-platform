"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { fromLocalInput, titleCase } from "@/lib/format";
import { ACTIVITY_TYPES, type Activity } from "@/lib/types";
import { DuePresets, ErrorBox } from "./ui";

export function ActivityForm({ leadId, onSaved }: { leadId?: string; onSaved: (a: Activity) => void }) {
  const [type, setType] = useState("call");
  const [desc, setDesc] = useState("");
  const [due, setDue] = useState("");
  const [done, setDone] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true); setErr(null);
    try {
      const a = await api<Activity>("/activities", { body: { lead_id: leadId ?? null, activity_type: type, description: desc, due_at: fromLocalInput(due), completed: done } });
      setDesc(""); setDue(""); setDone(false);
      onSaved(a);
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };
  return (
    <form onSubmit={submit} className="space-y-2">
      <ErrorBox error={err} />
      <div className="flex flex-wrap gap-1">
        {ACTIVITY_TYPES.map((t) => <button type="button" key={t} onClick={() => setType(t)} className={`rounded-full px-2.5 py-1 text-xs ${type === t ? "bg-brand-600 text-white" : "bg-slate-100 text-slate-600 hover:bg-slate-200"}`}>{t === "whatsapp" ? "WhatsApp" : titleCase(t)}</button>)}
      </div>
      <textarea className="input min-h-16" required placeholder={type === "note" ? "Internal note…" : "What happened / what needs to happen?"} value={desc} onChange={(e) => setDesc(e.target.value)} />
      <div>
        <div className="flex flex-wrap items-center gap-3">
          <label className="flex items-center gap-1.5 text-xs text-slate-600">Remind me <input type="datetime-local" className="input w-auto py-1 text-xs" value={due} onChange={(e) => setDue(e.target.value)} disabled={done} /></label>
          <label className="flex items-center gap-1.5 text-xs text-slate-600" title="Tick this to record something that already happened, like a call you just made"><input type="checkbox" checked={done} onChange={(e) => { setDone(e.target.checked); if (e.target.checked) setDue(""); }} /> Already done</label>
          <button className="btn-primary ml-auto py-1.5" disabled={busy}>{busy ? "Saving…" : done ? "Log it" : due ? "Set reminder" : "Save"}</button>
        </div>
        {!done && <DuePresets value={due} onChange={setDue} />}
      </div>
    </form>
  );
}
