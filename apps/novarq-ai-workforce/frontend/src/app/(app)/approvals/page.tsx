"use client";
import Link from "next/link";
import { useState } from "react";
import { ShieldCheck, Check, X } from "lucide-react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Card, Empty, Loading, PageHeader, StatusBadge, Tabs, Textarea, useToast } from "@/components/ui";
import { fmtDate, inr, titleCase } from "@/lib/utils";

const MONEY = ["total_amount", "subtotal", "tax_amount", "cgst", "sgst", "igst"];

function Payload({ p }: { p: any }) {
  if (!p || typeof p !== "object") return null;
  const entries = Object.entries(p).filter(([, v]) => v !== null && v !== "" && typeof v !== "object");
  const nested = Object.entries(p).filter(([, v]) => v && typeof v === "object");
  return (
    <div className="mt-3 grid gap-x-6 gap-y-1.5 rounded-lg bg-slate-50 p-3 text-sm sm:grid-cols-2">
      {entries.map(([k, v]) => <div key={k} className="flex justify-between gap-3"><span className="text-slate-500">{titleCase(k)}</span><span className="text-right font-medium text-slate-800">{MONEY.includes(k) ? inr(v as any) : String(v)}</span></div>)}
      {nested.length > 0 && <pre className="col-span-full max-h-40 overflow-auto text-[11px] text-slate-600">{JSON.stringify(Object.fromEntries(nested), null, 2)}</pre>}
    </div>
  );
}

export default function Approvals() {
  const [tab, setTab] = useState("pending");
  const { data, loading, reload } = useApi<any[]>(`/approvals?status=${tab}`, { poll: 8000 });
  const { me, can } = useAuth();
  const toast = useToast();
  const [comments, setComments] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState<string | null>(null);
  async function decide(id: string, decision: string) {
    setBusy(id + decision);
    try {
      const r = await api(`/approvals/${id}/decide`, { body: { decision, comment: comments[id] || null } });
      toast(`${decision === "approve" ? "Approved" : "Rejected"}${r.result?.error ? `: ${r.result.error}` : ""}`);
      reload(true);
    } catch (e: any) { toast(e.message, "err"); } finally { setBusy(null); }
  }
  return (
    <div>
      <PageHeader title="Approval Centre" description="Human-in-the-loop decisions for consequential actions. Workflows resume when you decide." icon={<ShieldCheck className="h-5 w-5" />} />
      <div className="mb-4"><Tabs value={tab} onChange={setTab} tabs={["pending", "approved", "rejected", "all"].map((v) => ({ value: v, label: titleCase(v) }))} /></div>
      {loading ? <Loading /> : (data || []).length === 0 ? <Card><Empty title={tab === "pending" ? "No pending approvals" : "Nothing here"} description="Approval requests created by workflows and email sends appear here." /></Card> : (
        <div className="space-y-4">
          {data!.map((a) => {
            const allowed = can("approvals.decide") && (!a.approver_role || [a.approver_role, "org_admin", "super_admin"].includes(me?.user.role || ""));
            return (
              <Card key={a.id} className="p-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2"><p className="font-semibold text-navy-900">{a.title}</p><StatusBadge status={a.status} /></div>
                    <p className="mt-1 text-sm text-slate-600">{a.description}</p>
                    <p className="mt-1 text-xs text-slate-500">Requested {fmtDate(a.created_at)} · Approver role <Badge>{titleCase(a.approver_role)}</Badge>
                      {a.execution_id && <> · <Link className="text-electric-600" href={`/executions/${a.execution_id}`}>View execution</Link></>}</p>
                    {a.decided_by && <p className="mt-1 text-xs text-slate-500">{titleCase(a.status)} by {a.decided_by} {fmtDate(a.decided_at)}{a.comment ? ` — “${a.comment}”` : ""}</p>}
                  </div>
                </div>
                <Payload p={a.payload} />
                {a.status === "pending" && (allowed ? (
                  <div className="mt-4 flex flex-wrap items-end gap-3">
                    <Textarea className="min-h-[40px] flex-1" rows={1} placeholder="Comment (optional)" value={comments[a.id] || ""} onChange={(e) => setComments({ ...comments, [a.id]: e.target.value })} />
                    <Button variant="success" loading={busy === a.id + "approve"} onClick={() => decide(a.id, "approve")}><Check className="h-4 w-4" />Approve</Button>
                    <Button variant="danger" loading={busy === a.id + "reject"} onClick={() => decide(a.id, "reject")}><X className="h-4 w-4" />Reject</Button>
                  </div>
                ) : <p className="mt-3 text-xs text-slate-500">You need the {titleCase(a.approver_role)} role to decide this request.</p>)}
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
