"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import type { Approval } from "@/lib/types";
import { titleCase, dateTime } from "@/lib/format";
import { useOnboarding } from "@/lib/onboarding";
import { useToast } from "./Toast";
import { Badge } from "./ui";

const TONE: Record<string, string> = {
  pending: "bg-amber-100 text-amber-800", executed: "bg-emerald-100 text-emerald-800", rejected: "bg-slate-200 text-slate-700",
  failed: "bg-rose-100 text-rose-800", expired: "bg-slate-100 text-slate-500",
};

export function ApprovalCard({ approval, onChange }: { approval: Approval; onChange?: (a: Approval) => void }) {
  const [a, setA] = useState(approval);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const toast = useToast();
  const { refresh } = useOnboarding();
  const decide = async (verb: "approve" | "reject") => {
    setBusy(true);
    setErr(null);
    try {
      const r = await api<Approval>(`/ai/approvals/${a.id}/${verb}`, { method: "POST" });
      setA(r);
      toast(r.status === "executed" ? "Approved and done" : r.status === "rejected" ? "Rejected. Nothing was changed." : `Status: ${titleCase(r.status)}`, r.status === "failed" ? "bad" : "good");
      refresh();
      onChange?.(r);
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="rounded-lg border border-amber-200 bg-amber-50/40 p-3">
      <div className="mb-1.5 flex items-center justify-between gap-2">
        <div className="text-xs font-semibold uppercase tracking-wide text-slate-600">AI suggests · {titleCase(a.action_name)}</div>
        <Badge className={TONE[a.status]}>{titleCase(a.status)}</Badge>
      </div>
      <pre className="whitespace-pre-wrap font-sans text-sm text-slate-800">{a.preview}</pre>
      {a.status === "pending" && <p className="mt-1.5 text-xs text-slate-500">Nothing has changed yet. Approve to apply it, or reject to discard it.</p>}
      {err && <div className="mt-2 text-xs text-rose-600">{err}</div>}
      {a.status === "failed" && a.result && <div className="mt-2 text-xs text-rose-600">{String((a.result as { error?: string }).error)}</div>}
      {a.status === "pending" ? (
        <div className="mt-3 flex items-center gap-2">
          <button className="btn-primary py-1.5" disabled={busy} onClick={() => decide("approve")} title="Make this change now">Approve</button>
          <button className="btn-secondary py-1.5" disabled={busy} onClick={() => decide("reject")} title="Discard it. Nothing changes.">Reject</button>
          <span className="ml-auto text-xs text-slate-400">expires {dateTime(a.expires_at)}</span>
        </div>
      ) : a.decided_at ? (
        <div className="mt-2 text-xs text-slate-500">Decided {dateTime(a.decided_at)}</div>
      ) : null}
    </div>
  );
}
