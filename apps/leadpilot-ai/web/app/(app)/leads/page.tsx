"use client";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { LeadForm } from "@/components/LeadForm";
import { useToast } from "@/components/Toast";
import { Empty, EmptyState, ErrorBox, Help, Modal, PageHeader, PriorityBadge, ScorePill, StageBadge } from "@/components/ui";
import { useOnboarding } from "@/lib/onboarding";
import { api, qs } from "@/lib/api";
import { dateTime, isOverdue, money, titleCase } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { useMembers } from "@/lib/members";
import { PRIORITIES, STAGES, type Lead } from "@/lib/types";

function LeadsInner() {
  const router = useRouter();
  const params = useSearchParams();
  const members = useMembers();
  const [q, setQ] = useState("");
  const [debounced, setDebounced] = useState("");
  const [status, setStatus] = useState("");
  const [priority, setPriority] = useState("");
  const [assigned, setAssigned] = useState("");
  const [followUp, setFollowUp] = useState("");
  const [sort, setSort] = useState("created_at");
  const [page, setPage] = useState(0);
  const [creating, setCreating] = useState(params.get("new") === "1");
  const [importing, setImporting] = useState(params.get("import") === "1");
  const toast = useToast();
  const { refresh } = useOnboarding();
  useEffect(() => { const t = setTimeout(() => { setDebounced(q); setPage(0); }, 250); return () => clearTimeout(t); }, [q]);
  const path = "/leads" + qs({ q: debounced, status, priority, assigned_to: assigned, follow_up: followUp, sort, limit: 25, offset: page * 25 });
  const { data, error, loading, reload } = useApi<{ items: Lead[]; total: number }>(path);

  return (
    <>
      <PageHeader title="Leads" subtitle={data ? `${data.total} lead(s). A lead is a person or business that might buy from you. Click one to see its history and next steps.` : undefined}
        actions={<><button className="btn-secondary" onClick={() => setImporting(true)}>Import CSV</button><button className="btn-primary" onClick={() => setCreating(true)}>+ New lead</button></>} />
      <div className="card mb-4 flex flex-wrap gap-2 p-3">
        <input className="input max-w-xs flex-1" placeholder="Search name, business, email, phone…" value={q} onChange={(e) => setQ(e.target.value)} />
        <select className="input w-auto" value={status} onChange={(e) => { setStatus(e.target.value); setPage(0); }}><option value="">All statuses</option>{STAGES.map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}</select>
        <select className="input w-auto" value={priority} onChange={(e) => { setPriority(e.target.value); setPage(0); }}><option value="">Any priority</option>{PRIORITIES.map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}</select>
        <select className="input w-auto" value={assigned} onChange={(e) => { setAssigned(e.target.value); setPage(0); }}><option value="">Anyone</option>{members.map((m) => <option key={m.user_id} value={m.user_id}>{m.full_name}</option>)}</select>
        <select className="input w-auto" value={followUp} onChange={(e) => { setFollowUp(e.target.value); setPage(0); }}><option value="">Any follow-up</option><option value="overdue">Overdue</option><option value="today">Due today</option><option value="upcoming">Upcoming</option><option value="none">Not scheduled</option></select>
        <select className="input w-auto" value={sort} onChange={(e) => setSort(e.target.value)}><option value="created_at">Newest</option><option value="score">Highest score</option><option value="next_follow_up_at">Next follow-up</option><option value="value">Highest value</option></select>
      </div>
      <ErrorBox error={error} />
      <div className="card overflow-x-auto">
        <table className="w-full min-w-[860px]">
          <thead className="border-b border-slate-200 bg-slate-50"><tr><th className="th"><span className="inline-flex items-center gap-1">Score <Help text="0 to 100. Higher means more likely to buy. Based on status, priority, deal value and recent activity." /></span></th><th className="th">Lead</th><th className="th">Status</th><th className="th">Priority</th><th className="th">Value</th><th className="th">Assigned</th><th className="th">Next follow-up</th><th className="th">Source</th></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {data?.items.map((l) => (
              <tr key={l.id} className="cursor-pointer hover:bg-slate-50" onClick={() => router.push(`/leads/${l.id}`)}>
                <td className="td"><ScorePill score={l.score} /></td>
                <td className="td"><Link href={`/leads/${l.id}`} className="font-medium hover:text-brand-600" onClick={(e) => e.stopPropagation()}>{l.title}</Link><div className="text-xs text-slate-500">{[l.contact?.name, l.contact?.company].filter(Boolean).join(" · ") || "—"}</div></td>
                <td className="td"><StageBadge stage={l.status} /></td>
                <td className="td"><PriorityBadge p={l.priority} /></td>
                <td className="td tabular-nums">{money(l.estimated_value)}</td>
                <td className="td text-slate-600">{l.assignee_name ?? "—"}</td>
                <td className={`td ${isOverdue(l.next_follow_up_at) && !["won", "lost"].includes(l.status) ? "font-medium text-rose-600" : "text-slate-600"}`}>{dateTime(l.next_follow_up_at)}</td>
                <td className="td text-slate-600">{l.source ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {data && !data.items.length && (loading ? <Empty>Loading…</Empty> : (debounced || status || priority || assigned || followUp) ? (
          <EmptyState icon="🔍" title="No leads match these filters" body="Try a different search or clear the filters.">
            <button className="btn-secondary" onClick={() => { setQ(""); setStatus(""); setPriority(""); setAssigned(""); setFollowUp(""); }}>Clear filters</button>
          </EmptyState>
        ) : (
          <EmptyState icon="👋" title="No leads yet" body="Add the people or businesses you are selling to. Type them in one by one, or import a spreadsheet (CSV) with columns like name, email, phone and company.">
            <button className="btn-primary" onClick={() => setCreating(true)}>+ Add a lead</button>
            <button className="btn-secondary" onClick={() => setImporting(true)}>Import CSV</button>
          </EmptyState>
        ))}
      </div>
      {data && data.total > 25 && (
        <div className="mt-3 flex items-center justify-end gap-2 text-sm">
          <button className="btn-secondary py-1" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button>
          <span className="text-slate-500">{page * 25 + 1}–{Math.min((page + 1) * 25, data.total)} of {data.total}</span>
          <button className="btn-secondary py-1" disabled={(page + 1) * 25 >= data.total} onClick={() => setPage(page + 1)}>Next</button>
        </div>
      )}
      <Modal open={creating} onClose={() => setCreating(false)} title="New lead" wide>
        <LeadForm onSaved={(l) => { setCreating(false); toast(`Lead “${l.title}” created`); refresh(); reload(); router.push(`/leads/${l.id}`); }} />
      </Modal>
      <Modal open={importing} onClose={() => setImporting(false)} title="Import leads from CSV">
        <ImportForm onDone={() => { reload(); refresh(); }} />
      </Modal>
    </>
  );
}

function ImportForm({ onDone }: { onDone: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [res, setRes] = useState<{ created: number; skipped_duplicates: number; errors: string[] } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setBusy(true); setErr(null);
    const fd = new FormData();
    fd.append("file", file);
    try { setRes(await api("/leads/import", { form: fd })); onDone(); } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };
  const sample = "title,contact_name,business_name,email,phone,source,industry,requirement,budget_range,priority,estimated_value\nWebsite redesign,Asha Rao,Rao Studio,asha@example.com,+919800000000,Website,Design,New website with booking,50k-75k,high,60000\n";
  return (
    <form onSubmit={submit} className="space-y-3 text-sm">
      <p className="text-slate-600">Columns (header row): <code className="text-xs">title, contact_name, business_name, email, phone, source, industry, requirement, budget_range, priority, estimated_value</code>. Rows whose email or phone matches an existing lead are skipped as duplicates.</p>
      <a className="text-xs font-medium text-brand-600" href={`data:text/csv;charset=utf-8,${encodeURIComponent(sample)}`} download="leadpilot-sample.csv">Download sample CSV</a>
      <input type="file" accept=".csv,text/csv" onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="block w-full text-sm" />
      <ErrorBox error={err} />
      {res && <div className="rounded-lg bg-emerald-50 p-3 text-emerald-800">Created {res.created}, skipped {res.skipped_duplicates} duplicate(s).{res.errors.length > 0 && <ul className="mt-1 list-disc pl-4 text-rose-700">{res.errors.map((x) => <li key={x}>{x}</li>)}</ul>}</div>}
      <div className="flex justify-end"><button className="btn-primary" disabled={!file || busy}>{busy ? "Importing…" : "Import"}</button></div>
    </form>
  );
}

export default function LeadsPage() {
  return <Suspense><LeadsInner /></Suspense>;
}
