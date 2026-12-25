"use client";

import Link from "next/link";
import { fmtDate, useApi } from "@/lib/api";
import { Card, Empty, ErrorBox, PageHead } from "@/components/ui";

export default function Published() {
  const { data, error } = useApi<any[]>("/api/reels?status=published");
  return (
    <>
      <PageHead title="Published content" sub="Everything this studio has posted to Instagram." actions={<Link className="btn" href="/analytics">See results</Link>} />
      <ErrorBox error={error} />
      <Card>{data && !data.length ? <Empty>Nothing is published yet. Approve a video, then publish or schedule it from <Link href="/approvals">the approval queue</Link>.</Empty> : (
        <div className="reels-grid">{data?.map((r) => <Link key={r.id} href={`/reels/${r.id}`} className="reel-tile">{r.cover_url ? <img className="thumb" src={r.cover_url} alt="" /> : <div className="thumb" />}<div className="t">{r.title}</div><div className="muted small">{r.series.code === "ST" ? "Studio" : r.series.title} · {fmtDate(r.updated_at)}</div></Link>)}</div>)}</Card>
    </>
  );
}
