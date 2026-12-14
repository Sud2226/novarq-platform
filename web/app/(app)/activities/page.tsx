"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { useToast } from "@/components/Toast";
import { useOnboarding } from "@/lib/onboarding";
import { ActivityForm } from "@/components/ActivityForm";
import { EmptyState, ErrorBox, Modal, PageHeader } from "@/components/ui";
import { api, qs } from "@/lib/api";
import { dateTime, isOverdue, titleCase } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { Activity } from "@/lib/types";

const EMPTY: Record<string, [string, string]> = {
  today: ["Nothing due today", "Tasks with a due date of today show up here. Add one, or open a lead and log a call with a reminder."],
  overdue: ["No overdue tasks", "Great job. Anything you miss will appear here so it doesn't get lost."],
  upcoming: ["Nothing scheduled", "Tasks due in the coming days will appear here."],
  open: ["No open tasks", "Add a task, or open a lead and log your next call or meeting with a reminder."],
  completed: ["Nothing completed yet", "Tasks you tick off will be listed here."],
};
const VIEWS = [["today", "Today"], ["overdue", "Overdue"], ["upcoming", "Upcoming"], ["open", "All open"], ["completed", "Completed"]] as const;

export default function Activities() {
  const [view, setView] = useState<string>("today");
  const [mine, setMine] = useState(false);
  const [adding, setAdding] = useState(false);
  const { data, error, reload } = useApi<Activity[]>("/activities" + qs({ view, mine: mine || undefined }));
  const toast = useToast();
  const { refresh } = useOnboarding();
  useEffect(() => { if (new URLSearchParams(window.location.search).get("new") === "1") setAdding(true); }, []);
  const complete = async (a: Activity) => {
    try { await api(`/activities/${a.id}/complete`, { method: "POST" }); toast("Marked as done"); refresh(); reload(); }
    catch (e) { toast((e as Error).message, "bad"); }
  };
  return (
    <>
      <PageHeader title="Tasks & follow-ups" subtitle="Your to-do list: calls to make, emails to send and reminders. Tick the circle when something is done." actions={<button className="btn-primary" onClick={() => setAdding(true)}>+ New task</button>} />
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
        {data?.length === 0 && (
          <EmptyState icon={view === "overdue" ? "✅" : "🗓️"} title={EMPTY[view]?.[0] ?? "Nothing here"} body={EMPTY[view]?.[1] ?? ""}>
            <button className="btn-primary" onClick={() => setAdding(true)}>+ New task</button>
            {view !== "open" && <button className="btn-secondary" onClick={() => setView("open")}>See all open tasks</button>}
          </EmptyState>
        )}
      </div>
      <Modal open={adding} onClose={() => setAdding(false)} title="New task"><p className="-mt-2 mb-3 text-xs text-slate-500">For a task about a specific customer, add it from that lead&apos;s page instead so it stays in their history.</p><ActivityForm onSaved={(a) => { setAdding(false); toast(a.due_at ? "Reminder set" : "Task saved"); refresh(); reload(); }} /></Modal>
    </>
  );
}
