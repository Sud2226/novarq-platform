"use client";

import Link from "next/link";
import { useState } from "react";
import { api, fmtDate, fmtNum, useApi } from "@/lib/api";
import { ActionButton, Card, Empty, ErrorBox, PageHead } from "@/components/ui";
import { JobLine, SourceNotice, useJob } from "@/components/trends";

export default function Competitors() {
  const d = useApi("/api/trends/competitors");
  const [name, setName] = useState("");
  const job = useJob(d.reload);
  return (
    <>
      <PageHead title="Competitor intelligence" sub="Public business and creator accounts you want to learn from." />
      <ErrorBox error={d.error} />
      <SourceNotice s={d.data?.source} />
      <Card title="Add an account">
        <div className="row gap"><input aria-label="Instagram username" placeholder="@username" value={name} onChange={(e) => setName(e.target.value)} style={{ maxWidth: 280 }} />
          <ActionButton kind="primary" disabled={!name.trim()} onClick={async () => { const r = await api("/api/trends/competitors", { method: "POST", json: { username: name } }); setName(""); d.reload(); job.start(r.job_id); }}>Add</ActionButton></div>
        <p className="small muted">{d.data?.note}</p>
      </Card>
      <JobLine job={job.job} />
      {d.data && !d.data.items.length && <Empty>No accounts yet.</Empty>}
      {d.data?.items.map((c: any) => (
        <Card key={c.id} title={`@${c.username}`} actions={<>
          <ActionButton kind="sm" disabled={job.busy} onClick={async () => job.start((await api(`/api/trends/competitors/${c.id}/refresh`, { method: "POST" })).job_id)}>Check now</ActionButton>
          <ActionButton kind="sm danger" confirm={`Remove @${c.username} and its saved posts?`} onClick={async () => { await api(`/api/trends/competitors/${c.id}`, { method: "DELETE" }); d.reload(); }}>Remove</ActionButton></>}>
          {c.last_error && <div className="alert warn small">{c.last_error}</div>}
          {!c.posts_read ? <p className="muted small">No posts read yet.</p> : (
            <div className="grid g2">
              <div className="small">
                <p><b>{fmtNum(c.followers_count)}</b> followers · <b>{c.posts_per_week ?? "—"}</b> posts a week · <b>{fmtNum(c.avg_interactions)}</b> average likes and comments{c.engagement_pct !== null && ` (${c.engagement_pct}% of followers)`}</p>
                <p>Usually posts at {c.usual_hours.join(" and ")} IST</p>
                <p>Formats: {c.formats.map((f: any) => `${f.format.toLowerCase()} (${f.posts}, ${fmtNum(f.avg_interactions)} each)`).join(", ")}</p>
                <p>Themes: {c.categories.map((x: any) => `${x.category} (${x.posts})`).join(", ")}</p>
                <p className="muted">{c.hashtags.map((h: any) => `#${h[0]}`).join(" ")}</p>
              </div>
              <div className="small"><b>Strongest posts</b>{c.top.map((p: any) => <div key={p.permalink} style={{ marginTop: 6 }}><a href={p.permalink} target="_blank" rel="noreferrer">{p.caption || "Open post"}</a> <span className="muted">{fmtNum(p.interactions)}</span></div>)}</div>
            </div>
          )}
          <p className="small muted">Checked {fmtDate(c.last_checked_at)}</p>
        </Card>
      ))}
      <Card title="Gaps you could fill">
        {!d.data?.gaps.length ? <Empty>Gaps appear once at least one account has been read and there are current topics.</Empty> :
          <ul className="plain">{d.data.gaps.map((g: any) => <li key={g.id}><Link href={`/trends/topic/${g.id}`}>{g.title}</Link> <span className="small muted">{Math.round(g.score)} · {g.category} · not mentioned by these accounts in 60 days</span></li>)}</ul>}
      </Card>
    </>
  );
}
