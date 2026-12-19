"use client";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useToast } from "@/components/Toast";
import { useOnboarding } from "@/lib/onboarding";
import { ActivityForm } from "@/components/ActivityForm";
import { ApprovalCard } from "@/components/ApprovalCard";
import { LeadForm } from "@/components/LeadForm";
import { Markdown } from "@/components/Markdown";
import { ErrorBox, Help, Modal, PageHeader, PriorityBadge, ScorePill, StageBadge } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { date, dateTime, isOverdue, money, titleCase } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { STAGES, type Activity, type AuditEntry, type ChatResponse, type Draft, type Lead, type Opportunity } from "@/lib/types";

export default function LeadDetail() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { can } = useAuth();
  const lead = useApi<Lead>(`/leads/${id}`);
  const acts = useApi<Activity[]>(`/leads/${id}/activities`);
  const opps = useApi<Opportunity[]>(`/opportunities?lead_id=${id}`);
  const drafts = useApi<Draft[]>(`/drafts?lead_id=${id}`);
  const history = useApi<AuditEntry[]>(`/leads/${id}/history`);
  const [editing, setEditing] = useState(false);
  const [oppOpen, setOppOpen] = useState(false);
  const [ai, setAi] = useState<ChatResponse | null>(null);
  const [aiBusy, setAiBusy] = useState<string | null>(null);
  const [aiErr, setAiErr] = useState<string | null>(null);
  const [draftView, setDraftView] = useState<Draft | null>(null);
  const toast = useToast();
  const { refresh: refreshOnboarding } = useOnboarding();
  useEffect(() => { if (new URLSearchParams(window.location.search).get("deal") === "1") setOppOpen(true); }, []);

  const l = lead.data;
  const refreshAll = () => { lead.reload(); acts.reload(); opps.reload(); drafts.reload(); history.reload(); refreshOnboarding(); };
  const runAgent = async (agent: string, instruction?: string) => {
    setAiBusy(agent); setAiErr(null);
    try { setAi(await api<ChatResponse>("/ai/agents/run", { body: { agent_type: agent, lead_id: id, instruction } })); }
    catch (e) { setAiErr((e as Error).message); } finally { setAiBusy(null); }
  };
  const setStatus = async (status: string) => {
    try { await api(`/leads/${id}`, { method: "PATCH", body: { status } }); toast(`Status changed to ${titleCase(status)}`); }
    catch (e) { alertErr(e); }
    refreshAll();
  };
  const alertErr = (e: unknown) => setAiErr((e as Error).message);
  const complete = async (a: Activity) => { await api(`/activities/${a.id}/complete`, { method: "POST" }); toast("Marked as done"); refreshAll(); };
  const archive = async () => {
    if (!confirm("Archive this lead?")) return;
    await api(`/leads/${id}`, { method: "DELETE" });
    toast("Lead archived");
    router.push("/leads");
  };

  if (lead.error) return <ErrorBox error={lead.error} />;
  if (!l) return <div className="text-sm text-slate-500">Loading…</div>;
  const c = l.contact;
  const phoneDigits = c?.phone?.replace(/\D/g, "");
  const closed = ["won", "lost"].includes(l.status);
  const openTask = acts.data?.find((a) => !a.completed_at && a.due_at);
  const next: { text: string; action?: React.ReactNode } | null = closed ? null
    : isOverdue(l.next_follow_up_at) ? { text: `Follow-up was due ${dateTime(l.next_follow_up_at)}. Get in touch now, then log what happened below.` }
    : !l.next_follow_up_at && !openTask ? { text: "No follow-up is planned for this lead. Log your next call or meeting with a reminder below so it isn't forgotten." }
    : opps.data && !opps.data.length && ["qualified", "proposal", "negotiation"].includes(l.status) ? { text: "This lead is qualified. Create a deal to track its value on the pipeline board.", action: <button className="btn-primary py-1 text-xs" onClick={() => setOppOpen(true)}>+ Create deal</button> }
    : null;
  return (
    <>
      <Link href="/leads" className="mb-2 inline-block text-xs text-slate-500 hover:text-slate-800">← Leads</Link>
      <PageHeader title={l.title} subtitle={[c?.name, c?.company].filter(Boolean).join(" · ") || undefined}
        actions={<><button className="btn-secondary" onClick={() => setEditing(true)}>Edit</button><button className="btn-ghost text-rose-600" onClick={archive}>Archive</button></>} />
      {l.duplicate_of.length > 0 && <div className="mb-4 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">Possible duplicate: {l.duplicate_of.map((d, i) => <Link key={d} href={`/leads/${d}`} className="underline">{i ? ", " : ""}lead {i + 1}</Link>)} share this email or phone.</div>}

      {next && <div className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-brand-100 bg-brand-50 px-4 py-3 text-sm text-slate-700"><span><span className="mr-1.5 font-semibold text-brand-700">Next step:</span>{next.text}</span>{next.action}</div>}
      <div className="mb-1 text-xs text-slate-500">Where is this lead now? Click to update.</div>
      <div className="mb-4 flex flex-wrap gap-1">
        {STAGES.map((s) => (
          <button key={s} onClick={() => setStatus(s)} className={`rounded-full px-3 py-1 text-xs font-medium ${l.status === s ? "bg-brand-600 text-white" : "bg-white text-slate-600 ring-1 ring-slate-200 hover:bg-slate-50"}`}>{titleCase(s)}</button>
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          <section className="card grid grid-cols-2 gap-x-6 gap-y-3 p-5 text-sm md:grid-cols-3">
            <Info label={<span className="inline-flex items-center gap-1">Score <Help text="0 to 100. Higher means more likely to buy. It rises with progress, priority, value and recent activity." /></span>}><ScorePill score={l.score} /></Info>
            <Info label="Status"><StageBadge stage={l.status} /></Info>
            <Info label="Priority"><PriorityBadge p={l.priority} /></Info>
            <Info label="Estimated value">{money(l.estimated_value)}</Info>
            <Info label="Budget range">{l.budget_range || "—"}</Info>
            <Info label="Source">{l.source || "—"}</Info>
            <Info label="Industry">{l.industry || "—"}</Info>
            <Info label="Assigned to">{l.assignee_name || "—"}</Info>
            <Info label="Next follow-up"><span className={isOverdue(l.next_follow_up_at) && !["won", "lost"].includes(l.status) ? "font-medium text-rose-600" : ""}>{dateTime(l.next_follow_up_at)}</span></Info>
            <Info label="Email">{c?.email ? <a className="text-brand-600" href={`mailto:${c.email}`}>{c.email}</a> : "—"}</Info>
            <Info label="Phone">{c?.phone ? <span className="flex gap-2"><a className="text-brand-600" href={`tel:${c.phone}`}>{c.phone}</a>{phoneDigits && <a className="text-emerald-600" target="_blank" rel="noreferrer" href={`https://wa.me/${phoneDigits}`}>WhatsApp</a>}</span> : "—"}</Info>
            <Info label="Created">{date(l.created_at)}</Info>
            {l.requirement && <div className="col-span-full"><div className="text-xs text-slate-500">Requirement</div><p className="mt-0.5 whitespace-pre-wrap">{l.requirement}</p></div>}
            {l.lost_reason && <div className="col-span-full"><div className="text-xs text-slate-500">Loss reason</div><p>{l.lost_reason}</p></div>}
          </section>

          <section className="card p-5">
            <div className="mb-3 flex items-center justify-between"><h2 className="text-sm font-semibold">Deals</h2><button className="btn-secondary py-1 text-xs" onClick={() => setOppOpen(true)}>+ Deal</button></div>
            {opps.data?.length ? (
              <ul className="divide-y divide-slate-100 text-sm">{opps.data.map((o) => <li key={o.id} className="flex items-center justify-between py-2"><span>{o.name}</span><span className="flex items-center gap-2"><StageBadge stage={o.stage} /><span className="tabular-nums">{money(o.amount)}</span><span className="text-xs text-slate-500">close {date(o.expected_close_date)}</span></span></li>)}</ul>
            ) : <p className="text-sm text-slate-500">No deal yet. When this lead is ready to buy, create a deal to track its value on the pipeline board.</p>}
          </section>

          <section className="card p-5">
            <h2 className="mb-1 text-sm font-semibold">Log a call, email or note</h2><p className="mb-3 text-xs text-slate-500">Record what happened, or set a reminder for what happens next.</p>
            <ActivityForm leadId={id} onSaved={refreshAll} />
            <h2 className="mb-2 mt-6 text-sm font-semibold">Timeline</h2>
            <ol className="relative space-y-3 border-l border-slate-200 pl-4">
              {acts.data?.map((a) => (
                <li key={a.id} className="text-sm">
                  <span className={`absolute -left-[5px] mt-1.5 h-2.5 w-2.5 rounded-full ${a.completed_at ? "bg-emerald-500" : isOverdue(a.due_at) ? "bg-rose-500" : "bg-slate-300"}`} />
                  <div className="flex flex-wrap items-center gap-2"><span className="font-medium">{a.activity_type === "whatsapp" ? "WhatsApp" : titleCase(a.activity_type)}</span><span className="text-xs text-slate-400">{dateTime(a.created_at)} · {a.assignee_name}</span>
                    {!a.completed_at && a.due_at && <span className={`text-xs ${isOverdue(a.due_at) ? "text-rose-600" : "text-slate-500"}`}>due {dateTime(a.due_at)}</span>}
                    {!a.completed_at && a.activity_type !== "note" && <button className="text-xs font-medium text-brand-600" onClick={() => complete(a)}>Mark done</button>}
                  </div>
                  <p className="whitespace-pre-wrap text-slate-700">{a.description}</p>
                </li>
              ))}
              {acts.data?.length === 0 && <li className="text-sm text-slate-500">Nothing logged yet. Everything you log above appears here in order.</li>}
            </ol>
          </section>
        </div>

        <div className="space-y-4">
          <section className="card p-5">
            <h2 className="mb-1 text-sm font-semibold">✦ AI assistant</h2><p className="mb-3 text-xs text-slate-500">One click to get a summary or a ready-to-send draft for this lead.</p>
            <div className="flex flex-wrap gap-2">
              <button className="btn-secondary py-1.5 text-xs" disabled={!!aiBusy} onClick={() => runAgent("lead_assistant")}>{aiBusy === "lead_assistant" ? "Thinking…" : "Summarise & next action"}</button>
              <button className="btn-secondary py-1.5 text-xs" disabled={!!aiBusy} onClick={() => runAgent("followup_assistant", "Draft a follow-up email for this lead.")}>{aiBusy === "followup_assistant" ? "Thinking…" : "Draft follow-up"}</button>
              <button className="btn-secondary py-1.5 text-xs" disabled={!!aiBusy} onClick={() => runAgent("proposal_assistant", "Draft a proposal email for this customer.")}>{aiBusy === "proposal_assistant" ? "Thinking…" : "Draft proposal"}</button>
              <button className="btn-secondary py-1.5 text-xs" disabled={!!aiBusy} onClick={() => runAgent("proposal_assistant", "Prepare a quotation draft for this customer.")}>Quotation</button>
            </div>
            <ErrorBox error={aiErr} />
            {ai && <div className="mt-4 space-y-3"><Markdown text={ai.reply} />{ai.proposed_actions.map((p) => <ApprovalCard key={p.id} approval={p} onChange={refreshAll} />)}</div>}
            <p className="mt-3 text-xs text-slate-400">The AI only reads this workspace through permission-checked tools. Changes need your approval and are audited.</p>
          </section>
          <section className="card p-5">
            <h2 className="mb-2 text-sm font-semibold">Drafts</h2>
            {drafts.data?.length ? <ul className="space-y-1 text-sm">{drafts.data.map((d) => <li key={d.id}><button className="text-left hover:text-brand-600" onClick={() => setDraftView(d)}><span className="text-xs uppercase text-slate-400">{d.kind}</span> {d.subject}</button></li>)}</ul> : <p className="text-sm text-slate-500">Approved AI email and quotation drafts appear here.</p>}
          </section>
          {can("rep") && (
            <section className="card p-5">
              <h2 className="mb-2 text-sm font-semibold">History</h2>
              <ul className="space-y-1.5 text-xs text-slate-600">{history.data?.slice(0, 15).map((h) => <li key={h.id}><span className={h.actor_type === "ai" ? "text-violet-600" : ""}>{h.actor_type === "ai" ? "✦ AI" : h.actor_type}</span> · {h.action} · <span className="text-slate-400">{dateTime(h.created_at)}</span></li>)}</ul>
            </section>
          )}
        </div>
      </div>

      <Modal open={editing} onClose={() => setEditing(false)} title="Edit lead" wide><LeadForm lead={l} onSaved={() => { setEditing(false); refreshAll(); }} /></Modal>
      <Modal open={oppOpen} onClose={() => setOppOpen(false)} title="New deal"><OppForm lead={l} onSaved={() => { setOppOpen(false); toast("Deal created. You can find it on the pipeline board."); refreshAll(); }} /></Modal>
      <Modal open={!!draftView} onClose={() => setDraftView(null)} title={draftView?.subject || ""} wide>
        {draftView && <DraftBody d={draftView} />}
      </Modal>
    </>
  );
}

function Info({ label, children }: { label: React.ReactNode; children: React.ReactNode }) {
  return <div><div className="text-xs text-slate-500">{label}</div><div className="mt-0.5">{children}</div></div>;
}

function DraftBody({ d }: { d: Draft }) {
  const total = d.line_items?.reduce((s, i) => s + i.quantity * i.unit_price, 0) ?? 0;
  return (
    <div className="space-y-3 text-sm">
      <pre className="whitespace-pre-wrap font-sans">{d.body}</pre>
      {d.line_items && <table className="w-full"><tbody>{d.line_items.map((i, k) => <tr key={k} className="border-t border-slate-100"><td className="py-1">{i.description}</td><td className="text-right">{i.quantity} × {money(i.unit_price)}</td></tr>)}<tr className="border-t font-semibold"><td className="py-1">Total</td><td className="text-right">{money(total)}</td></tr></tbody></table>}
      <button className="btn-secondary" onClick={() => navigator.clipboard.writeText(`${d.subject}\n\n${d.body}`)}>Copy to clipboard</button>
      <p className="text-xs text-slate-400">Drafts are never sent automatically. Review, then send from your own email.</p>
    </div>
  );
}

function OppForm({ lead, onSaved }: { lead: Lead; onSaved: () => void }) {
  const [f, setF] = useState({ name: lead.title, amount: lead.estimated_value ? String(Number(lead.estimated_value)) : "", expected_close_date: "", stage: lead.status });
  const [err, setErr] = useState<string | null>(null);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    try { await api("/opportunities", { body: { lead_id: lead.id, name: f.name, amount: Number(f.amount || 0), expected_close_date: f.expected_close_date || null, stage: f.stage } }); onSaved(); }
    catch (e) { setErr((e as Error).message); }
  };
  return (
    <form onSubmit={submit} className="space-y-3">
      <ErrorBox error={err} />
      <div><label className="label">Name</label><input className="input" required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></div>
      <div className="grid grid-cols-3 gap-3">
        <div><label className="label">Amount (₹)</label><input className="input" type="number" min={0} value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} /></div>
        <div><label className="label">Expected close</label><input className="input" type="date" value={f.expected_close_date} onChange={(e) => setF({ ...f, expected_close_date: e.target.value })} /></div>
        <div><label className="label">Stage</label><select className="input" value={f.stage} onChange={(e) => setF({ ...f, stage: e.target.value as Lead["status"] })}>{STAGES.filter((s) => s !== "lost").map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}</select></div>
      </div>
      <div className="flex justify-end"><button className="btn-primary">Create</button></div>
    </form>
  );
}
