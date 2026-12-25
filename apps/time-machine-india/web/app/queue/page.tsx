"use client";

import Link from "next/link";
import { useApi } from "@/lib/api";
import { Card, Empty, ErrorBox, Kpi, PageHead } from "@/components/ui";
import { PostRow } from "@/components/social";

const GROUPS: [string, string, string[]][] = [["attention", "Needs you", ["failed", "needs_reauth"]], ["working", "On its way", ["queued", "uploading", "processing", "publishing"]], ["planned", "Planned", ["scheduled"]], ["done", "Last 7 days", ["published", "cancelled"]]];

export default function Queue() {
  const { data, error, reload } = useApi("/api/social/queue", { poll: 8000 });
  return (
    <>
      <PageHead title="Publishing queue" sub="Each account is handled on its own, so a problem with one never stops the others." actions={<Link className="btn primary" href="/publish">New post</Link>} />
      <ErrorBox error={error} />
      {data && <div className="kpis">{GROUPS.map(([k, l]) => <Kpi key={k} label={k === "done" ? "Published in 7 days" : l} value={data.counts[k]} />)}</div>}
      {GROUPS.map(([k, l, st]) => { const rows = (data?.items ?? []).filter((x: any) => st.includes(x.status)); if (k === "done") rows.reverse(); return (rows.length > 0 || k === "planned") && <Card key={k} title={l}>{rows.length ? rows.map((x: any) => <PostRow key={x.id} x={x} onDone={reload} />) : <Empty>Nothing is planned. <Link href="/publish">Plan a post</Link></Empty>}</Card>; })}
      <p className="small muted">The app checks for due posts every minute. A temporary problem is tried again up to four times, with longer pauses. A post whose fate is unclear is never repeated by itself.</p>
    </>
  );
}
