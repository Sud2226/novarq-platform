"use client";
import Link from "next/link";
import { useState } from "react";
import { ErrorBox, Modal, PageHeader } from "@/components/ui";
import { api } from "@/lib/api";
import { date, money, titleCase } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { STAGES, type Opportunity, type Stage } from "@/lib/types";

const HEAD: Record<Stage, string> = { new: "border-t-slate-400", contacted: "border-t-sky-500", qualified: "border-t-indigo-500", proposal: "border-t-violet-500", negotiation: "border-t-amber-500", won: "border-t-emerald-500", lost: "border-t-rose-500" };

export default function Pipeline() {
  const { data, error, setData, reload } = useApi<Opportunity[]>("/opportunities");
  const [drag, setDrag] = useState<string | null>(null);
  const [over, setOver] = useState<Stage | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [pending, setPending] = useState<{ opp: Opportunity; stage: Stage } | null>(null);
  const [reason, setReason] = useState("");

  const move = async (opp: Opportunity, stage: Stage, win_loss_reason?: string) => {
    if (opp.stage === stage) return;
    if ((stage === "lost" || stage === "won") && win_loss_reason === undefined) { setPending({ opp, stage }); setReason(opp.win_loss_reason || ""); return; }
    const prev = data;
    setData((data || []).map((o) => (o.id === opp.id ? { ...o, stage } : o)));  // optimistic
    try { await api(`/opportunities/${opp.id}/stage`, { method: "PATCH", body: { stage, win_loss_reason: win_loss_reason || null } }); setErr(null); reload(); }
    catch (e) { setData(prev); setErr((e as Error).message); }
  };

  const total = (s: Stage) => (data || []).filter((o) => o.stage === s).reduce((a, o) => a + Number(o.amount), 0);
  return (
    <>
      <PageHeader title="Opportunities" subtitle="Drag cards between stages. Won and lost ask for a reason." />
      <ErrorBox error={error || err} />
      <div className="-mx-4 overflow-x-auto px-4 pb-4">
        <div className="flex min-w-max gap-3">
          {STAGES.map((s) => {
            const cards = (data || []).filter((o) => o.stage === s);
            return (
              <div key={s} onDragOver={(e) => { e.preventDefault(); setOver(s); }} onDragLeave={() => setOver(null)}
                onDrop={() => { const o = data?.find((x) => x.id === drag); setOver(null); setDrag(null); if (o) move(o, s); }}
                className={`w-64 shrink-0 rounded-xl border-t-4 ${HEAD[s]} bg-slate-100/70 p-2 ${over === s ? "ring-2 ring-brand-500" : ""}`}>
                <div className="mb-2 flex items-baseline justify-between px-1">
                  <span className="text-sm font-semibold">{titleCase(s)} <span className="font-normal text-slate-500">{cards.length}</span></span>
                  <span className="text-xs tabular-nums text-slate-500">{money(total(s))}</span>
                </div>
                <div className="min-h-24 space-y-2">
                  {cards.map((o) => (
                    <div key={o.id} draggable onDragStart={() => setDrag(o.id)} onDragEnd={() => setDrag(null)}
                      className={`card cursor-grab p-3 text-sm active:cursor-grabbing ${drag === o.id ? "opacity-50" : ""}`}>
                      <div className="font-medium leading-snug">{o.name}</div>
                      <div className="mt-1 flex items-center justify-between text-xs text-slate-500"><span className="tabular-nums font-medium text-slate-700">{money(o.amount)}</span><span>{o.owner_name}</span></div>
                      <div className="mt-1 flex items-center justify-between text-xs text-slate-400">
                        <span>close {date(o.expected_close_date)}</span>
                        {o.lead_id && <Link href={`/leads/${o.lead_id}`} className="text-brand-600">Lead →</Link>}
                      </div>
                      {o.win_loss_reason && <div className="mt-1 text-xs text-slate-500">Reason: {o.win_loss_reason}</div>}
                      <select aria-label="Move to stage" className="mt-2 w-full rounded border border-slate-200 bg-white px-1 py-0.5 text-xs lg:hidden" value={o.stage} onChange={(e) => move(o, e.target.value as Stage)}>
                        {STAGES.map((x) => <option key={x} value={x}>{titleCase(x)}</option>)}
                      </select>
                    </div>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      </div>
      <Modal open={!!pending} onClose={() => setPending(null)} title={`Mark as ${pending?.stage}`}>
        <form onSubmit={(e) => { e.preventDefault(); if (pending) move(pending.opp, pending.stage, reason); setPending(null); }} className="space-y-3">
          <div><label className="label">{pending?.stage === "lost" ? "Loss reason (required)" : "Win reason (optional)"}</label><input className="input" required={pending?.stage === "lost"} value={reason} onChange={(e) => setReason(e.target.value)} placeholder={pending?.stage === "lost" ? "e.g. Chose a cheaper vendor" : "e.g. Strong referral"} /></div>
          <div className="flex justify-end"><button className="btn-primary">Save</button></div>
        </form>
      </Modal>
    </>
  );
}
