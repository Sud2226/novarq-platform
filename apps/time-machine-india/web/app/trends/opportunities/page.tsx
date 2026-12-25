"use client";

import Link from "next/link";
import { useState } from "react";
import { api, useApi } from "@/lib/api";
import { ActionButton, Badge, Card, Empty, ErrorBox, PageHead } from "@/components/ui";
import { Basis, JobLine, Score, useJob } from "@/components/trends";

export default function Opportunities() {
  const [status, setStatus] = useState("new");
  const d = useApi(`/api/trends/ideas?status=${status}&page_size=30`);
  const job = useJob(d.reload);
  return (
    <>
      <PageHead title="Content opportunities" sub="What to publish next, and why."
        actions={<ActionButton kind="primary" disabled={job.busy} onClick={async () => job.start((await api("/api/trends/schedules/ideas/run", { method: "POST" })).job_id)}>Find new ideas</ActionButton>} />
      <JobLine job={job.job} />
      <ErrorBox error={d.error} />
      <div className="chips" style={{ marginBottom: 16 }}>{[["new", "To review"], ["used", "Used"], ["dismissed", "Dismissed"]].map(([k, l]) => <button key={k} className={`chip ${k === status ? "on" : ""}`} onClick={() => setStatus(k)}>{l}</button>)}</div>
      {d.data && !d.data.items.length && <Empty>{status === "new" ? "No ideas waiting. Run research first, then click Find new ideas." : "Nothing here."}</Empty>}
      <div className="grid g2">
        {d.data?.items.map((i: any) => (
          <Card key={i.id} title={<Link href={`/trends/topic/${i.topic.id}`}>{i.topic.title}</Link>}>
            <h2 style={{ fontSize: 19, marginBottom: 8 }}>{i.title}</h2>
            <Score score={i.topic.score} band={i.topic.band} />
            <p>{i.angle}</p>
            {i.hook && <p><b>Hook:</b> {i.hook}</p>}
            {i.outline.length > 0 && <ol className="small">{i.outline.map((o: string, n: number) => <li key={n}>{o}</li>)}</ol>}
            {i.caption && <p className="small" style={{ whiteSpace: "pre-wrap" }}>{i.caption}</p>}
            <p className="small muted">{i.hashtags.join(" ")}</p>
            {i.relevance && <p className="small">Audience fit: {Math.round(i.relevance.value)}/100 <Basis value={i.relevance.basis} /></p>}
            <p className="small">Post: {i.window.text} <Basis value={i.window.basis === "measured" ? "measured" : "rule"} /></p>
            <div className="row gap">
              <Link className="btn primary sm" href={`/trends/studio?topic=${i.topic.id}`}>Create content</Link>
              {status !== "dismissed" ? <ActionButton kind="sm ghost" onClick={async () => { await api(`/api/trends/ideas/${i.id}`, { method: "PATCH", json: { status: "dismissed" } }); d.reload(); }}>Dismiss</ActionButton>
                : <ActionButton kind="sm" onClick={async () => { await api(`/api/trends/ideas/${i.id}`, { method: "PATCH", json: { status: "new" } }); d.reload(); }}>Restore</ActionButton>}
              <Badge value={i.engine === "rules" ? "simple rule" : "written by AI"} tone="muted" />
            </div>
          </Card>
        ))}
      </div>
    </>
  );
}
