"use client";
import { useState } from "react";
import { PipelineChart } from "@/components/PipelineChart";
import { Empty, ErrorBox, PageHeader, Stat } from "@/components/ui";
import { qs } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { dateTime, money } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { AuditEntry, Summary } from "@/lib/types";

export default function Reports() {
  const { can } = useAuth();
  const s = useApi<Summary>("/dashboard/summary");
  const p = useApi<{ stages: { stage: string; count: number; value: number }[] }>("/dashboard/pipeline");
  const [actor, setActor] = useState("");
  const audit = useApi<AuditEntry[]>(can("manager") ? "/audit-logs" + qs({ actor_type: actor, limit: 200 }) : null, [actor]);
  const usage = useApi<{ provider: string; model: string; requests: number; input_tokens: number; output_tokens: number; estimated_cost_usd: number }[]>(can("admin") ? "/ai/usage" : null);
  const k = s.data;
  return (
    <>
      <PageHeader title="Reports" subtitle="Performance, AI usage and the audit trail." />
      {k && <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Win rate (closed opps)" value={`${k.conversion_rate}%`} />
        <Stat label="Lead → won" value={`${k.lead_conversion_rate}%`} />
        <Stat label="Won value" value={money(k.won_value)} />
        <Stat label="Open pipeline" value={money(k.pipeline_value)} />
      </div>}
      <section className="card mb-4 p-5"><h2 className="mb-3 text-sm font-semibold">Pipeline value by stage</h2>{p.data && <PipelineChart stages={p.data.stages} />}</section>
      {can("admin") && (
        <section className="card mb-4 p-5">
          <h2 className="mb-3 text-sm font-semibold">AI usage</h2>
          <ErrorBox error={usage.error} />
          {usage.data?.length ? (
            <table className="w-full text-sm"><thead><tr><th className="th">Provider</th><th className="th">Model</th><th className="th text-right">Requests</th><th className="th text-right">Input tokens</th><th className="th text-right">Output tokens</th><th className="th text-right">Est. cost (USD)</th></tr></thead>
              <tbody>{usage.data.map((u) => <tr key={u.model} className="border-t border-slate-100"><td className="td">{u.provider}</td><td className="td">{u.model}</td><td className="td text-right tabular-nums">{u.requests}</td><td className="td text-right tabular-nums">{u.input_tokens.toLocaleString()}</td><td className="td text-right tabular-nums">{u.output_tokens.toLocaleString()}</td><td className="td text-right tabular-nums">${u.estimated_cost_usd.toFixed(4)}</td></tr>)}</tbody></table>
          ) : <Empty>No AI usage yet.</Empty>}
        </section>
      )}
      {can("manager") ? (
        <section className="card p-5">
          <div className="mb-3 flex items-center justify-between"><h2 className="text-sm font-semibold">Audit log</h2>
            <select className="input w-auto py-1 text-xs" value={actor} onChange={(e) => setActor(e.target.value)}><option value="">All actors</option><option value="user">Users</option><option value="ai">AI</option><option value="system">System</option></select></div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] text-sm"><thead><tr><th className="th">When</th><th className="th">Actor</th><th className="th">Action</th><th className="th">Entity</th><th className="th">Details</th></tr></thead>
              <tbody>{audit.data?.map((a) => (
                <tr key={a.id} className="border-t border-slate-100 align-top">
                  <td className="td whitespace-nowrap text-slate-500">{dateTime(a.created_at)}</td>
                  <td className="td">{a.actor_type === "ai" ? <span className="text-violet-600">✦ AI</span> : a.actor_type}</td>
                  <td className="td font-mono text-xs">{a.action}</td>
                  <td className="td text-xs text-slate-500">{a.entity_type}</td>
                  <td className="td"><details className="text-xs"><summary className="cursor-pointer text-slate-500">view</summary><pre className="mt-1 max-w-md overflow-x-auto whitespace-pre-wrap rounded bg-slate-50 p-2">{JSON.stringify({ before: a.before_data, after: a.after_data }, null, 2)}</pre></details></td>
                </tr>))}</tbody></table>
          </div>
        </section>
      ) : <p className="text-sm text-slate-500">The audit log is visible to managers and above.</p>}
    </>
  );
}
