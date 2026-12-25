"use client";

import Link from "next/link";
import { api, fmtDate, fmtNum, useApi } from "@/lib/api";
import { ActionButton, Card, Empty, ErrorBox, Kpi, PageHead } from "@/components/ui";

export default function SeriesAnalytics() {
  const s = useApi("/api/analytics/summary");
  const w = useApi("/api/analytics/weekly");
  const d = s.data;
  const t = d?.totals ?? {};
  const v = (n?: number) => (d?.has_data ? fmtNum(n) : "—");
  return (
    <>
      <PageHead title="Nostalgia series results" sub="By series, year and category. Real numbers from Instagram only."
        actions={<ActionButton kind="primary" onClick={async () => { await api("/api/analytics/refresh", { method: "POST" }); setTimeout(() => { s.reload(); w.reload(); }, 4000); }}>Refresh insights</ActionButton>} />
      <ErrorBox error={s.error} />
      <div className="kpis">
        <Kpi label="Views" value={v(t.views)} /><Kpi label="Reach" value={v(t.reach)} /><Kpi label="Shares" value={v(t.shares)} />
        <Kpi label="Saves" value={v(t.saved)} /><Kpi label="Comments" value={v(t.comments)} />
        <Kpi label="Engagement rate" value={d?.engagement_rate_pct != null ? `${d.engagement_rate_pct}%` : "—"} />
        <Kpi label="Follower growth" value={d?.follower_growth != null ? fmtNum(d.follower_growth) : "—"} />
      </div>
      <Card title="Weekly report">
        <p className="small muted" style={{ marginTop: 0 }}>{w.data?.note}</p>
        <p>{w.data?.published_this_week ?? 0} reel(s) published in the last 7 days.</p>
        <ul>{(w.data?.suggestions ?? []).map((x: string) => <li key={x}>{x}</li>)}</ul>
      </Card>
      <div className="grid g3">
        {[["By series", d?.by_series], ["By year", d?.by_year], ["By category", d?.by_category]].map(([title, rows]: any) => (
          <Card key={title} title={title}>
            {!rows?.length ? <Empty>No data yet.</Empty> : (
              <table><thead><tr><th /><th>Reels</th><th>Avg views</th><th>Shares</th><th>Saves</th></tr></thead><tbody>
                {rows.map((r: any) => <tr key={r.key}><td>{r.key}</td><td>{r.reels}</td><td>{fmtNum(r.avg_views)}</td><td>{fmtNum(r.shares)}</td><td>{fmtNum(r.saved)}</td></tr>)}
              </tbody></table>
            )}
          </Card>
        ))}
      </div>
      <Card title="Per reel">
        {!d?.reels?.length ? <Empty>Nothing published yet.</Empty> : (
          <table><thead><tr><th>Reel</th><th>Published</th><th>Views</th><th>Reach</th><th>Likes</th><th>Comments</th><th>Shares</th><th>Saves</th></tr></thead><tbody>
            {d.reels.map((r: any) => (
              <tr key={r.publish_job_id}>
                <td><Link href={`/reels/${r.reel_id}`}>{r.title}</Link>{r.permalink && <> · <a href={r.permalink} target="_blank" rel="noreferrer">IG ↗</a></>}</td>
                <td>{fmtDate(r.published_at, false)}</td>
                {["views", "reach", "likes", "comments", "shares", "saved"].map((k) => <td key={k}>{r.has_insights ? fmtNum(r.metrics[k]) : "—"}</td>)}
              </tr>
            ))}
          </tbody></table>
        )}
      </Card>
    </>
  );
}
