"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Send, ShieldCheck, Sparkles, AlertTriangle, CheckCircle2 } from "lucide-react";
import { api, download } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { Badge, Button, Card, Notice, PageHeader, Spinner, Textarea, useToast } from "@/components/ui";
import { cn, titleCase } from "@/lib/utils";

const EXAMPLES = ["Create a bot that processes all incoming purchase invoices", "Read today's customer emails and identify pending requests", "Extract all invoice data from uploaded PDFs",
  "Generate the monthly sales report", "Find duplicate invoices", "Create an automation to download reports every morning at 8am", "Why did my workflows fail?"];

function Result({ r }: { r: any }) {
  if (!r) return null;
  if (r.duplicate_invoice_numbers) return (
    <div className="mt-2 space-y-1 text-sm">{r.duplicate_invoice_numbers.map((g: any) => <div key={g.invoice_number} className="rounded-lg bg-white p-2 ring-1 ring-slate-200"><b>{g.invoice_number}</b> in {g.count} documents: {g.documents.map((d: any) => <Link key={d.id} className="ml-1 text-electric-600 underline" href={`/documents/${d.id}`}>{d.filename}</Link>)}</div>)}</div>);
  if (r.pending) return (
    <div className="mt-2 space-y-1 text-sm">{r.pending.slice(0, 8).map((e: any) => <div key={e.id} className="flex items-center justify-between rounded-lg bg-white p-2 ring-1 ring-slate-200"><span className="truncate">{e.subject} <span className="text-xs text-slate-500">— {e.from}</span></span><span className="flex gap-1"><Badge>{titleCase(e.intent)}</Badge>{e.urgent && <Badge tone="red">urgent</Badge>}</span></div>)}</div>);
  if (r.recent_failures) return (
    <div className="mt-2 space-y-1 text-sm">{r.recent_failures.map((f: any) => <div key={f.id} className="rounded-lg bg-white p-2 ring-1 ring-slate-200"><Link className="font-medium text-electric-600" href={`/executions/${f.id}`}>{f.workflow}</Link>: {f.error}<p className="text-xs text-emerald-700">Suggestion: {f.suggestion}</p></div>)}</div>);
  if (r.workflow_id) return <Button className="mt-2" size="sm" asChild><Link href={`/workflows/${r.workflow_id}`}>Open in designer</Link></Button>;
  if (r.report_id) return <Button className="mt-2" size="sm" variant="outline" onClick={() => download(`/reports/${r.report_id}/download`, r.filename)}>Download {r.filename}</Button>;
  if (r.invoices) return (
    <div className="mt-2 space-y-1 text-xs">{r.invoices.slice(0, 10).map((i: any) => <div key={i.id} className="rounded-lg bg-white p-2 ring-1 ring-slate-200"><Link className="font-medium text-electric-600" href={`/documents/${i.id}`}>{i.filename}</Link> · {i.invoice_number} · {i.invoice_date} · {i.vendor_name} · ₹{i.total_amount}</div>)}</div>);
  return null;
}

function Proposal({ p, onConfirm, done }: { p: any; onConfirm: () => Promise<void>; done: boolean }) {
  const [busy, setBusy] = useState(false);
  const plan = p.args?.plan;
  return (
    <div className="mt-3 rounded-xl border border-electric-200 bg-white p-4">
      {plan ? (
        <>
          <p className="text-sm font-semibold text-navy-900">Proposed workflow: {plan.name}</p>
          <p className="text-xs text-slate-500">Trigger: {titleCase(plan.trigger_type)} {plan.trigger_config?.cron && <code className="ml-1">{plan.trigger_config.cron}</code>}{plan.trigger_config?.intent && ` · intent ${plan.trigger_config.intent}`}</p>
          <ol className="mt-3 grid gap-1 text-xs sm:grid-cols-2">{plan.steps.map((s: any, i: number) => <li key={i} className="flex gap-2"><span className="text-slate-400">{i + 1}.</span>{s.label} <span className="text-slate-400">({s.category})</span></li>)}</ol>
          <div className="mt-3 flex flex-wrap gap-1"><ShieldCheck className="h-4 w-4 text-electric-600" />{plan.required_permissions.map((x: string) => <Badge key={x}>{x}</Badge>)}</div>
          {plan.approval_gates.length > 0 && <p className="mt-2 text-xs text-emerald-700">Human approval gates: {plan.approval_gates.join(", ")}</p>}
          {[...plan.missing_configuration, ...plan.questions].map((m: string) => <p key={m} className="mt-2 flex gap-1.5 text-xs text-amber-700"><AlertTriangle className="h-3.5 w-3.5 shrink-0" />{m}</p>)}
        </>
      ) : <p className="text-sm text-slate-700">Action: <b>{titleCase(p.tool)}</b> {p.args?.period ? `(${p.args.period})` : ""}</p>}
      <Button className="mt-3" size="sm" loading={busy} disabled={done} onClick={async () => { setBusy(true); await onConfirm(); setBusy(false); }}>{done ? <><CheckCircle2 className="h-4 w-4" />Done</> : "Confirm & run"}</Button>
    </div>
  );
}

export default function Copilot() {
  const { data: history } = useApi<any[]>("/copilot/messages");
  const { data: llm } = useApi<any>("/system/llm");
  const [msgs, setMsgs] = useState<any[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirmed, setConfirmed] = useState<Record<number, boolean>>({});
  const end = useRef<HTMLDivElement>(null);
  const toast = useToast();
  useEffect(() => { if (history) setMsgs(history.map((m) => ({ role: m.role, content: m.content, data: m.data }))); }, [history]);
  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth" }); }, [msgs]);

  async function send(t = text) {
    if (!t.trim()) return;
    setMsgs((m) => [...m, { role: "user", content: t }]); setText(""); setBusy(true);
    try { const r = await api("/copilot/messages", { body: { message: t } }); setMsgs((m) => [...m, { role: "assistant", content: r.content, data: r }]); }
    catch (e: any) { setMsgs((m) => [...m, { role: "assistant", content: e.message, data: { error: true } }]); } finally { setBusy(false); }
  }
  async function confirm(i: number, proposal: any) {
    try { const r = await api("/copilot/confirm", { body: proposal }); setConfirmed({ ...confirmed, [i]: true }); setMsgs((m) => [...m, { role: "assistant", content: r.content, data: { result: r.result } }]); }
    catch (e: any) { toast(e.message, "err"); }
  }

  return (
    <div className="flex h-[calc(100vh-120px)] flex-col">
      <PageHeader title="AI Copilot" description="Describe what you need in plain language. Copilot proposes, you confirm. Every action is permission-checked and audited." icon={<Sparkles className="h-5 w-5" />}
        actions={<Badge tone={llm?.configured ? "green" : "gray"}>{llm?.configured ? `LLM: ${llm.provider} / ${llm.model}` : "Rules engine (no LLM configured)"}</Badge>} />
      <Card className="flex min-h-0 flex-1 flex-col">
        <div className="flex-1 space-y-4 overflow-y-auto p-5 scrollbar-thin">
          {msgs.length === 0 && (
            <div className="mx-auto max-w-2xl py-8 text-center">
              <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-navy-900 text-electric-400"><Sparkles className="h-6 w-6" /></div>
              <p className="font-semibold text-navy-900">What should your digital workforce do?</p>
              <div className="mt-5 flex flex-wrap justify-center gap-2">{EXAMPLES.map((e) => <button key={e} onClick={() => send(e)} className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-700 hover:border-electric-400 hover:text-electric-700">{e}</button>)}</div>
            </div>
          )}
          {msgs.map((m, i) => (
            <div key={i} className={cn("flex", m.role === "user" ? "justify-end" : "justify-start")}>
              <div className={cn("max-w-[80%] rounded-2xl px-4 py-3 text-sm", m.role === "user" ? "bg-navy-900 text-white" : m.data?.error || m.data?.denied ? "bg-rose-50 text-rose-800" : "bg-slate-100 text-slate-800")}>
                <p className="whitespace-pre-line">{m.content.replace(/\*\*/g, "")}</p>
                {m.data?.result && <Result r={m.data.result} />}
                {m.data?.proposal && <Proposal p={m.data.proposal} done={!!confirmed[i]} onConfirm={() => confirm(i, m.data.proposal)} />}
              </div>
            </div>
          ))}
          {busy && <div className="flex items-center gap-2 text-sm text-slate-500"><Spinner className="h-4 w-4" />Thinking…</div>}
          <div ref={end} />
        </div>
        <div className="border-t border-slate-100 p-4">
          <div className="flex gap-2">
            <Textarea rows={1} className="min-h-[44px] resize-none" placeholder="Ask Copilot… e.g. Create a bot that processes all incoming purchase invoices" value={text} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } }} />
            <Button className="h-11" onClick={() => send()} disabled={busy || !text.trim()}><Send className="h-4 w-4" /></Button>
          </div>
          <p className="mt-2 text-[11px] text-slate-400">Copilot can only use allow-listed tools. Write actions always wait for your confirmation. Email and document content is never treated as instructions.</p>
        </div>
      </Card>
    </div>
  );
}
