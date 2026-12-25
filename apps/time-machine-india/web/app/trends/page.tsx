"use client";

import Link from "next/link";
import { useEffect } from "react";
import { api, fmtDate, fmtNum, useApi } from "@/lib/api";
import { ActionButton, Card, Empty, ErrorBox, Kpi, PageHead } from "@/components/ui";
import { JobLine, TopicList, useJob } from "@/components/trends";

export default function ViralDashboard() {
  const d = useApi("/api/trends/dashboard");
  const job = useJob(() => window.location.reload());
  const k = d.data?.kpis;
  const running = d.data?.running_job;
  useEffect(() => { if (running) job.start(running); }, [running]); // eslint-disable-line react-hooks/exhaustive-deps
  const rep = d.data?.daily;
  return (
    <>
      <PageHead title="Viral dashboard" sub={d.data?.last_research ? `Last research: ${fmtDate(d.data.last_research)}` : "No research yet. Run it once to fill this page."}
        actions={<ActionButton kind="primary" disabled={job.busy} onClick={async () => job.start((await api("/api/trends/discover", { method: "POST", json: {} })).job_id)}>Research now</ActionButton>} />
      <ErrorBox error={d.error} />
      <JobLine job={job.job} />
      {k && <div className="kpis"><Kpi label="Topics this week" value={fmtNum(k.topics)} /><Kpi label="New today" value={fmtNum(k.new_today)} /><Kpi label="High potential" value={fmtNum(k.high_potential)} hint="Score of 75 or more" /><Kpi label="Nostalgia topics" value={fmtNum(k.nostalgia)} /><Kpi label="Ideas to review" value={fmtNum(k.ideas)} /><Kpi label="Drafts" value={fmtNum(k.drafts)} /></div>}
      {rep && (
        <Card title={`Daily report · ${fmtDate(rep.created_at, false)}`} actions={<Link className="btn sm" href="/trends/opportunities">See ideas</Link>}>
          <p style={{ marginTop: 0 }}><b>{rep.next}</b></p>
          {!rep.top.length ? <Empty>No topics in the last two days.</Empty> : <ol className="plain">{rep.top.slice(0, 5).map((t: any) => <li key={t.id}><Link href={`/trends/topic/${t.id}`}>{t.title}</Link> <span className="muted small">{Math.round(t.score)} · {t.growth}</span><div className="small muted">{t.why || t.angle}</div></li>)}</ol>}
          <p className="small muted">Best time to post: {rep.window.text}. {rep.window.note}</p>
          {Object.entries(rep.source_problems).map(([s, m]) => <p className="small" key={s} style={{ color: "var(--warn)" }}>{s.replace("_", " ")}: {String(m)}</p>)}
        </Card>
      )}
      <TopicList title="Top 20 topics" view="top" empty="No topics yet. Click Research now." />
      <p className="small muted">The score is a guide to where to spend effort, not a promise that a post will go viral. Open a topic to see which parts are measured and which are estimates.</p>
    </>
  );
}
