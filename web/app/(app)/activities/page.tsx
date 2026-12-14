"use client";
import Link from "next/link";
import { useState } from "react";
import { ActivityForm } from "@/components/ActivityForm";
import { Empty, ErrorBox, Modal, PageHeader } from "@/components/ui";
import { api, qs } from "@/lib/api";
import { dateTime, isOverdue, titleCase } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { Activity } from "@/lib/types";

const VIEWS = [["today", "Today"], ["overdue", "Overdue"], ["upcoming", "Upcoming"], ["open", "All open"], ["completed", "Completed"]] as const;

export default function Activities() {
  const [view, setView] = useState<string>("today");
  const [mine, setMine] = useState(false);
  const [adding, setAdding] = useState(false);
  const { data, error, reload } = useApi<Activity[]>("/activities" + qs({ view, mine: mine || undefined }));
  const complete = async (a: Activity) => { await api(`/activities/${a.id}/complete`, { method: "POST" }); reload(); };
  return (
    <>
      <PageHeader title="Activities & follow-ups" actions={<button className="btn-primary" onClick={() => setAdding(true)}>+ New task</button>} />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        {VIEWS.map(([k, label]) => <button key={k} onClick={() => setView(k)} className={`rounded-full px-3 py-1.5 text-sm ${view === k ? "bg-brand-600 text-white" : "bg-white text-slate-600 ring-1 ring-slate-200"}`}>{label}</button>)}
        <label className="ml-auto flex items-center gap-1.5 text-sm text-slate-600"><input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} /> Only mine</label>
      </div>
      <ErrorBox error={error} />
      <div className="card divide-y divide-slate-100">
        {data?.map((a) => (
          <div key={a.id} className="flex items-start gap-3 p-3">
            <button onClick={() => !a.completed_at && complete(a)} disabled={!!a.completed_at} aria-label="Complete"
              className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full border text-xs ${a.completed_at ? "border-emerald-500 bg-emerald-500 text-white" : "border-slate-300 hover:border-brand-500"}`}>{a.completed_at ? "✓" : ""}</button>
            <div className="min-w-0 flex-1">
              <div className="text-sm"><span className="font-medium">{a.activity_type === "whatsapp" ? "WhatsApp" : titleCase(a.activity_type)}</span> · {a.description}</div>
              <div className="mt-0.5 flex flex-wrap gap-x-3 text-xs text-slate-500">
                {a.lead_title && <Link href={`/leads/${a.lead_id}`} className="text-brand-600">{a.lead_title}</Link>}
                {a.due_at && <span className={!a.completed_at && isOverdue(a.due_at) ? "font-medium text-rose-600" : ""}>due {dateTime(a.due_at)}</span>}
                {a.completed_at && <span>done {dateTime(a.completed_at)}</span>}
                <span>{a.assignee_name}</span>
              </div>
            </div>
          </div>
        ))}
        {data?.length === 0 && <Empty>Nothing here.</Empty>}
      </div>
      <Modal open={adding} onClose={() => setAdding(false)} title="New task (not linked to a lead)"><ActivityForm onSaved={() => { setAdding(false); reload(); }} /></Modal>
    </>
  );
}
