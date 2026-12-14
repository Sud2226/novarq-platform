"use client";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { ApprovalCard } from "@/components/ApprovalCard";
import { Markdown } from "@/components/Markdown";
import { Badge, ErrorBox } from "@/components/ui";
import { api } from "@/lib/api";
import { dateTime, titleCase } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { AgentRun, Approval, ChatResponse, Lead, ToolCall } from "@/lib/types";

interface Msg { role: "user" | "assistant"; content: string; actions?: Approval[]; tools?: ToolCall[] }

const PROMPTS = [
  "Which leads need follow-up?",
  "Identify leads that need attention and create follow-up tasks",
  "Summarise my sales pipeline",
  "Which opportunities have not been contacted recently?",
  "Summarise today's sales activities",
];
const LEAD_PROMPTS = ["Summarise this lead", "Suggest the next action for this lead", "Draft a proposal for this customer", "Prepare a quotation draft"];

function CopilotInner() {
  const initial = useSearchParams().get("q");
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [leadId, setLeadId] = useState("");
  const [preauth, setPreauth] = useState(false);
  const leads = useApi<{ items: Lead[] }>("/leads?limit=100&sort=score");
  const pending = useApi<Approval[]>("/ai/approvals?status=pending");
  const runs = useApi<AgentRun[]>("/ai/agents/runs?limit=15");
  const cfg = useApi<{ provider: string; model: string }>("/ai/config");
  const end = useRef<HTMLDivElement>(null);
  const sentInitial = useRef(false);

  useEffect(() => {
    end.current?.scrollIntoView({ behavior: "smooth" });
  }, [msgs, busy]);

  const send = async (text: string) => {
    if (!text.trim() || busy) return;
    const history = msgs.map(({ role, content }) => ({ role, content })).slice(-10);
    setMsgs((m) => [...m, { role: "user", content: text }]);
    setInput("");
    setBusy(true);
    setErr(null);
    try {
      const r = await api<ChatResponse>(`/ai/copilot/chat${preauth ? "?preauthorise=create_followup_task" : ""}`, { body: { message: text, history, lead_id: leadId || null } });
      setMsgs((m) => [...m, { role: "assistant", content: r.reply, actions: r.proposed_actions, tools: r.tool_calls }]);
      pending.reload();
      runs.reload();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  useEffect(() => {
    if (initial && !sentInitial.current) { sentInitial.current = true; send(initial); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initial]);

  return (
    <div className="grid gap-4 lg:h-[calc(100vh-4rem)] lg:grid-cols-[1fr_320px]">
      <section className="card flex min-h-[70vh] flex-col overflow-hidden">
        <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 p-3">
          <h1 className="mr-auto font-semibold">✦ AI Copilot</h1>
          {cfg.data && <Badge className={cfg.data.provider === "mock" ? "bg-amber-100 text-amber-800" : "bg-emerald-100 text-emerald-800"}>{cfg.data.provider === "mock" ? "Demo mode (no AI key)" : cfg.data.model}</Badge>}
          <select className="input w-56 py-1.5 text-xs" value={leadId} onChange={(e) => setLeadId(e.target.value)} aria-label="Context">
            <option value="">Context: whole workspace</option>
            {leads.data?.items.map((l) => <option key={l.id} value={l.id}>Lead: {l.title}</option>)}
          </select>
          <label className="flex items-center gap-1 text-xs text-slate-600" title="Follow-up tasks are created without asking. Everything else still needs approval."><input type="checkbox" checked={preauth} onChange={(e) => setPreauth(e.target.checked)} /> Pre-authorise follow-up tasks</label>
        </div>
        <div className="flex-1 space-y-4 overflow-y-auto p-4">
          {!msgs.length && (
            <div className="mx-auto max-w-lg py-8 text-center">
              <p className="mb-4 text-sm text-slate-500">Ask about your leads, pipeline and follow-ups. I read your CRM through permission-checked tools, and any change I propose waits for your approval.</p>
              <div className="flex flex-wrap justify-center gap-2">{(leadId ? LEAD_PROMPTS : PROMPTS).map((p) => <button key={p} className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-700 hover:border-brand-500" onClick={() => send(p)}>{p}</button>)}</div>
            </div>
          )}
          {msgs.map((m, i) => (
            <div key={i} className={m.role === "user" ? "flex justify-end" : ""}>
              {m.role === "user" ? (
                <div className="max-w-[80%] rounded-2xl rounded-br-sm bg-brand-600 px-3.5 py-2 text-sm text-white">{m.content}</div>
              ) : (
                <div className="max-w-[90%] space-y-3">
                  <div className="rounded-2xl rounded-bl-sm bg-slate-100 px-3.5 py-2.5"><Markdown text={m.content} /></div>
                  {m.tools && m.tools.length > 0 && (
                    <details className="text-xs text-slate-500"><summary className="cursor-pointer">Used {m.tools.length} tool call(s)</summary>
                      <ul className="mt-1 space-y-0.5 pl-3">{m.tools.map((t, j) => <li key={j}><code>{t.tool}</code> · {t.status}{t.error ? `: ${t.error}` : ""}</li>)}</ul>
                    </details>
                  )}
                  {m.actions?.map((a) => <ApprovalCard key={a.id} approval={a} onChange={() => { pending.reload(); runs.reload(); }} />)}
                </div>
              )}
            </div>
          ))}
          {busy && <div className="text-sm text-slate-400">Thinking…</div>}
          <ErrorBox error={err} />
          <div ref={end} />
        </div>
        <form className="flex gap-2 border-t border-slate-200 p-3" onSubmit={(e) => { e.preventDefault(); send(input); }}>
          <input className="input" placeholder="Ask LeadPilot AI…" value={input} onChange={(e) => setInput(e.target.value)} maxLength={4000} />
          <button className="btn-primary" disabled={busy || !input.trim()}>Send</button>
        </form>
      </section>
      <aside className="space-y-4 lg:overflow-y-auto">
        <section className="card p-4">
          <h2 className="mb-2 text-sm font-semibold">Pending approvals {pending.data?.length ? `(${pending.data.length})` : ""}</h2>
          <div className="space-y-2">
            {pending.data?.map((a) => <ApprovalCard key={a.id} approval={a} onChange={() => { pending.reload(); runs.reload(); }} />)}
            {pending.data?.length === 0 && <p className="text-xs text-slate-500">Nothing waiting.</p>}
          </div>
        </section>
        <section className="card p-4">
          <h2 className="mb-2 text-sm font-semibold">Execution history</h2>
          <ul className="space-y-2 text-xs">
            {runs.data?.map((r) => (
              <li key={r.id} className="border-b border-slate-100 pb-2">
                <div className="flex justify-between"><span className="font-medium">{titleCase(r.agent_type)}</span><span className={r.status === "failed" ? "text-rose-600" : r.status === "awaiting_approval" ? "text-amber-600" : "text-slate-500"}>{titleCase(r.status)}</span></div>
                <div className="truncate text-slate-600">{r.input_summary}</div>
                <div className="text-slate-400">{dateTime(r.created_at)} · {r.tool_calls?.length ?? 0} tool calls</div>
              </li>
            ))}
          </ul>
        </section>
      </aside>
    </div>
  );
}

export default function Copilot() {
  return <Suspense><CopilotInner /></Suspense>;
}
