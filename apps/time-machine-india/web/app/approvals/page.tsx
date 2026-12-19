"use client";

import Link from "next/link";
import { api, fmtDate, useApi } from "@/lib/api";
import { ActionButton, Badge, Card, Empty, ErrorBox, PageHead } from "@/components/ui";

export default function Approvals() {
  const pending = useApi<any[]>("/api/reels?status=pending_approval", { poll: 6000 });
  const approved = useApi<any[]>("/api/reels?status=approved,scheduled");
  const reload = () => { pending.reload(); approved.reload(); };
  return (
    <>
      <PageHead title="APPROVAL QUEUE" sub="Nothing is scheduled or published until a person approves the exact render below." />
      <ErrorBox error={pending.error} />
      <Card title={`Waiting for review (${pending.data?.length ?? 0})`}>
        {!pending.data?.length ? <Empty>Nothing waiting. Freshly rendered reels land here.</Empty> : (
          <div className="grid g3">
            {pending.data.map((r) => (
              <div key={r.id} className="col">
                <video className="player" src={r.video_url} poster={r.cover_url} controls playsInline preload="none" />
                <div className="row gap"><b>{r.title}</b></div>
                <div className="muted small">{r.series.code} · Part {r.episode.number} · {r.duration_s?.toFixed(1)} s · {fmtDate(r.updated_at)}</div>
                <div className="row gap">
                  <ActionButton kind="good sm" confirm="Approve this exact render for scheduling/publishing?" onClick={async () => { await api(`/api/reels/${r.id}/approve`, { method: "POST", json: { editor: "editor" } }); reload(); }}>Approve</ActionButton>
                  <ActionButton kind="danger sm" onClick={async () => { const note = window.prompt("What should change?") ?? ""; await api(`/api/reels/${r.id}/reject`, { method: "POST", json: { note, editor: "editor" } }); reload(); }}>Reject</ActionButton>
                  <Link className="btn sm" href={`/reels/${r.id}`}>Open studio</Link>
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>
      <Card title="Approved content queue">
        {!approved.data?.length ? <Empty>No approved reels yet.</Empty> : (
          <table><thead><tr><th>Reel</th><th>Series</th><th>Status</th><th>Updated</th></tr></thead><tbody>
            {approved.data.map((r) => (
              <tr key={r.id}><td><Link href={`/reels/${r.id}`}>{r.title}</Link></td><td>{r.series.code} · Part {r.episode.number}</td><td><Badge value={r.status} /></td><td>{fmtDate(r.updated_at)}</td></tr>
            ))}
          </tbody></table>
        )}
      </Card>
    </>
  );
}
