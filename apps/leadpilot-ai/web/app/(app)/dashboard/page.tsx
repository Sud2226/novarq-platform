"use client";
import Link from "next/link";
import { useState } from "react";
import { Markdown } from "@/components/Markdown";
import { PipelineChart } from "@/components/PipelineChart";
import { GettingStarted } from "@/components/GettingStarted";
import { Empty, ErrorBox, PageHeader, PriorityBadge, Stat } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { dateTime, money, titleCase } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { ChatResponse, Summary } from "@/lib/types";

interface FollowUps {
  leads: { id: string; title: string; next_follow_up_at: string; overdue: boolean; priority: string; status: string; assignee_name: string | null }[];
  activities: { id: string; lead_id: string | null; lead_title: string | null; activity_type: string; description: string; due_at: string; overdue: boolean }[];
}
interface Recent { id: string; lead_id: string | null; lead_title: string | null; activity_type: string; description: string; created_at: string; completed_at: string | null; assignee_name: string | null }

export default function Dashboard() {
  const { user } = useAuth();
  const s = useApi<Summary>("/dashboard/summary");
  const p = useApi<{ stages: { stage: string; count: number; value: number }[]; stagnant: { id: string; name: string; stage: string; days_in_stage: number; amount: number }[] }>("/dashboard/pipeline");
  const f = useApi<FollowUps>("/dashboard/follow-ups?days=3");
  const r = useApi<Recent[]>("/dashboard/recent-activities");
  const [brief, setBrief] = useState<string | null>(null);
  const [briefing, setBriefing] = useState(false);
  const [briefErr, setBriefErr] = useState<string | null>(null);

  const daily = async () => {
    setBriefing(true);
    setBriefErr(null);
    try {
      const res = await api<ChatResponse>("/ai/agents/run", { body: { agent_type: "sales_analyst", instruction: "Give me a short daily summary: today's tasks, overdue follow-ups, and the pipeline, with the 3 most important things to do today." } });
      setBrief(res.reply);
    } catch (e) { setBriefErr((e as Error).message); } finally { setBriefing(false); }
  };

  const k = s.data;
  const empty = !!k && k.total_leads === 0;
  const reloadAll = () => { s.reload(); p.reload(); f.reload(); r.reload(); };
  const overdueLeads = f.data?.leads.filter((l) => l.overdue) ?? [];
  return (
    <>
      <PageHeader title={`Good ${new Date().getHours() < 12 ? "morning" : new Date().getHours() < 17 ? "afternoon" : "evening"}, ${user?.full_name.split(" ")[0]}`} subtitle={empty ? "Let's set up your workspace. It takes about 5 minutes." : "Here is where your sales stand today."} actions={<Link href="/leads?new=1" className="btn-primary">+ New lead</Link>} />
      <ErrorBox error={s.error} />
      <GettingStarted empty={empty} onLoaded={reloadAll} />
      {k && !empty && (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
          <Stat label="Total leads" help="Everyone who has shown interest, at any stage." value={k.total_leads} hint={`${k.new_leads_this_month} new this month`} />
          <Stat label="Qualified leads" value={k.qualified_leads} help="Leads you have confirmed have a real need and budget." />
          <Stat label="Open deals" help="Deals in the pipeline that are not yet won or lost." value={k.open_opportunities} hint={`Won ${k.won_opportunities} · Lost ${k.lost_opportunities}`} />
          <Stat label="Pipeline value" help="Total value of all open deals." value={money(k.pipeline_value)} hint={`Won ${money(k.won_value)}`} />
          <Stat label="Win rate" help="Share of closed deals that you won. Lead conversion is the share of leads that became customers." value={`${k.conversion_rate}%`} hint={`Lead conversion ${k.lead_conversion_rate}%`} tone="good" />
          <Stat label="Follow-ups due" help="Leads whose follow-up date is today or already passed. Open Leads and filter by Overdue to work through them." value={k.follow_ups_due} hint="today or earlier" tone={k.follow_ups_due ? "warn" : undefined} />
          <Stat label="Overdue tasks" help="Reminders and tasks past their due time. See Tasks & follow-ups." value={k.overdue_activities} tone={k.overdue_activities ? "warn" : undefined} />
          <Stat label="New leads this month" value={k.new_leads_this_month} />
          <Stat label="Deals won" value={k.won_opportunities} />
          <Stat label="Deals lost" value={k.lost_opportunities} />
        </div>
      )}

      {!empty && <>
      <div className="mt-6 grid gap-4 lg:grid-cols-3">
        <section className="card p-5 lg:col-span-2">
          <h2 className="mb-1 text-sm font-semibold">Pipeline by stage</h2>
          <p className="mb-4 text-xs text-slate-500">How many deals sit at each step, and what they are worth. <Link href="/pipeline" className="text-brand-600 hover:underline">Open the board →</Link></p>
          {p.data ? <PipelineChart stages={p.data.stages} /> : <Empty>Loading…</Empty>}
          {!!p.data?.stagnant.length && (
            <div className="mt-5 border-t border-slate-100 pt-4">
              <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Stagnant 14+ days</div>
              <ul className="space-y-1 text-sm">{p.data.stagnant.slice(0, 4).map((o) => <li key={o.id} className="flex justify-between"><span>{o.name}</span><span className="text-slate-500">{titleCase(o.stage)} · {o.days_in_stage}d · {money(o.amount)}</span></li>)}</ul>
            </div>
          )}
        </section>
        <section className="card flex flex-col p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold">✦ AI daily summary</h2>
            <button className="btn-secondary py-1 text-xs" onClick={daily} disabled={briefing}>{briefing ? "Thinking…" : brief ? "Refresh" : "Generate"}</button>
          </div>
          <ErrorBox error={briefErr} />
          {brief ? <div className="max-h-80 overflow-y-auto"><Markdown text={brief} /></div> : <p className="text-sm text-slate-500">Get an AI briefing of today&apos;s tasks, overdue follow-ups and pipeline. Read-only: it never changes data.</p>}
        </section>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <section className="card p-5">
          <h2 className="mb-3 text-sm font-semibold">Overdue & upcoming follow-ups</h2>
          {f.data && !f.data.leads.length && !f.data.activities.length && <Empty>You are all caught up. Nothing due in the next 3 days 🎉</Empty>}
          <ul className="divide-y divide-slate-100">
            {f.data?.leads.slice(0, 8).map((l) => (
              <li key={l.id} className="flex items-center justify-between gap-2 py-2 text-sm">
                <Link href={`/leads/${l.id}`} className="truncate hover:text-brand-600">{l.title}</Link>
                <span className="flex shrink-0 items-center gap-2"><PriorityBadge p={l.priority} /><span className={`text-xs ${l.overdue ? "font-medium text-rose-600" : "text-slate-500"}`}>{dateTime(l.next_follow_up_at)}</span></span>
              </li>
            ))}
          </ul>
          {overdueLeads.length > 0 && <Link href="/copilot?q=Identify%20leads%20that%20need%20attention%20and%20create%20follow-up%20tasks" className="mt-3 inline-block text-xs font-medium text-brand-600">✦ Ask AI to plan follow-ups for {overdueLeads.length} overdue lead(s) →</Link>}
        </section>
        <section className="card p-5">
          <h2 className="mb-3 text-sm font-semibold">Recent activities</h2>
          {r.data && !r.data.length && <Empty>Calls, emails and notes you log will show up here.</Empty>}
          <ul className="divide-y divide-slate-100">
            {r.data?.map((a) => (
              <li key={a.id} className="py-2 text-sm">
                <div className="flex justify-between gap-2"><span className="truncate"><span className="text-slate-500">{titleCase(a.activity_type)}:</span> {a.description}</span><span className="shrink-0 text-xs text-slate-400">{dateTime(a.created_at)}</span></div>
                {a.lead_title && <Link href={`/leads/${a.lead_id}`} className="text-xs text-slate-500 hover:text-brand-600">{a.lead_title}</Link>}
              </li>
            ))}
          </ul>
        </section>
      </div>
      </>}
    </>
  );
}
