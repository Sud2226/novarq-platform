"use client";

import Link from "next/link";
import { useState } from "react";
import { fmtDate, fmtNum, useApi } from "@/lib/api";
import { Card, Empty, ErrorBox, PageHead } from "@/components/ui";
import { SOURCE, Spark } from "@/components/trends";

function Group({ title, rows }: { title: string; rows: any[] }) {
  return <Card title={title}>{!rows.length ? <Empty>No published reels with insights yet.</Empty> : <table><thead><tr><th /><th>Posts</th><th>Engagement</th><th>Shares</th><th>Saves</th></tr></thead><tbody>{rows.map((r) => <tr key={r.key}><td>{r.key}</td><td>{r.posts}</td><td>{r.engagement_pct}%</td><td>{r.share_pct}%</td><td>{r.save_pct}%</td></tr>)}</tbody></table>}</Card>;
}
function Best({ title, rows, field, unit }: { title: string; rows: any[]; field: string; unit: string }) {
  return <Card title={title}>{!rows.length ? <Empty>No data yet.</Empty> : <ol className="plain">{rows.map((r) => <li key={r.reel_id}><Link href={`/reels/${r.reel_id}`}>{r.hook || r.title}</Link> <span className="muted small">{r[field]}{unit}</span></li>)}</ol>}</Card>;
}

export default function TrendAnalytics() {
  const [days, setDays] = useState(30);
  const h = useApi(`/api/trends/history?days=${days}`);
  const a = useApi("/api/trends/analytics");
  const d = a.data;
  return (
    <>
      <PageHead title="Trend analytics" sub="How topics changed, and what your own posts teach you." />
      <ErrorBox error={h.error || a.error} />
      <Card title="Then and now" actions={<select aria-label="Period" value={days} onChange={(e) => setDays(Number(e.target.value))} style={{ width: 150 }}>{[7, 30, 90, 180].map((n) => <option key={n} value={n}>Last {n} days</option>)}</select>}>
        {!h.data?.items.length ? <Empty>Comparisons need two measurements at least 6 hours apart.</Empty> : (
          <table className="stack"><thead><tr><th>Topic</th><th>Before</th><th>Now</th><th>Change</th><th /></tr></thead><tbody>{h.data.items.slice(0, 25).map((r: any) => (
            <tr key={`${r.id}${r.source}${r.before_at}`}><td data-l="Topic"><Link href={`/trends/topic/${r.id}`}>{r.title}</Link><div className="small muted">{SOURCE[r.source] ?? r.source}, {r.metric.replace(/_/g, " ")}</div></td><td data-l="Before">{fmtNum(r.before)}<div className="small muted">{fmtDate(r.before_at, false)}</div></td><td data-l="Now">{fmtNum(r.now)}<div className="small muted">{fmtDate(r.now_at, false)}</div></td><td data-l="Change" style={{ color: r.change_pct > 0 ? "var(--good)" : undefined }}>{r.change_pct === null ? "—" : `${r.change_pct > 0 ? "+" : ""}${r.change_pct}%`}</td><td><Spark points={r.points} /></td></tr>))}</tbody></table>
        )}
      </Card>
      {d && <>
        <div className={`alert ${d.ready ? "good" : "info"}`}><b>{d.ready ? `Learning from ${d.posts} published posts` : `Learning starts after ${d.needed} published posts with insights (${d.posts} so far)`}</b><p className="small">{d.method}</p></div>
        <Card title="Score against result"><p style={{ marginTop: 0 }}>{d.prediction.rank_correlation !== null && <b>{d.prediction.rank_correlation} </b>}{d.prediction.note}</p>
          {d.prediction.pairs.length > 0 && <table><thead><tr><th>Reel</th><th>Score before</th><th>Engagement after</th></tr></thead><tbody>{d.prediction.pairs.map((r: any) => <tr key={r.reel_id}><td><Link href={`/reels/${r.reel_id}`}>{r.title}</Link></td><td>{Math.round(r.predicted)}</td><td>{r.engagement_pct}%</td></tr>)}</tbody></table>}
          <p className="small muted">Best time to post: {d.window.text}. {d.window.note}</p></Card>
        <div className="grid g2"><Group title="By category" rows={d.by_category} /><Group title="By language" rows={d.by_language} /><Best title="Best hooks" rows={d.best_hooks} field="engagement_pct" unit="% engagement" /><Best title="Most shared" rows={d.most_shared} field="share_pct" unit="% shared" /><Best title="Most saved" rows={d.most_saved} field="save_pct" unit="% saved" /><Best title="Watched longest" rows={d.best_watched} field="watched_pct" unit="% watched" /></div>
      </>}
    </>
  );
}
