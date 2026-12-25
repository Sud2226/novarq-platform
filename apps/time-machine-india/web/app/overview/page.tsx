"use client";

import Link from "next/link";
import { useApi, fmtNum, fmtDate } from "@/lib/api";
import { Badge, Card, Empty, ErrorBox, Kpi, PageHead } from "@/components/ui";

export default function Overview() {
  const { data, error } = useApi("/api/dashboard", { poll: 8000 });
  const { data: prov } = useApi("/api/system/providers");
  const k = data?.kpis ?? {};
  const p = data?.performance ?? {};
  const t = p.totals ?? {};
  const perf = (v: number | undefined) => (p.has_data ? fmtNum(v) : "—");
  return (
    <>
      <PageHead
        title="Reels overview"
        sub="Recreate India's 2000–2017 memories, one reel at a time."
        actions={<Link className="btn primary" href="/series">Generate a reel</Link>}
      />
      <ErrorBox error={error} />
      {prov?.warnings?.length > 0 && (
        <div className="alert warn">
          <b>Setup status</b>
          <ul>
            {prov.warnings.map((w: string) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
          <p className="small muted">Details in <Link href="/settings">Settings</Link>.</p>
        </div>
      )}
      <div className="kpis">
        <Kpi label="Total reels generated" value={fmtNum(k.total_reels)} />
        <Kpi label="Pending approvals" value={fmtNum(k.pending_approvals)} />
        <Kpi label="Scheduled reels" value={fmtNum(k.scheduled)} />
        <Kpi label="Published reels" value={fmtNum(k.published)} />
        <Kpi label="Failed publishing jobs" value={fmtNum(k.failed_publishing)} />
        <Kpi label="Verified facts" value={fmtNum(k.verified_facts)} hint={`${fmtNum(k.candidate_facts)} awaiting verification`} />
      </div>
      <Card title="Instagram performance">
        {!p.has_data && (
          <p className="muted small" style={{ marginTop: 0 }}>
            These numbers come only from the Instagram Insights API. They stay blank until a reel is published and insights are refreshed.
          </p>
        )}
        <div className="kpis" style={{ marginBottom: 0 }}>
          <Kpi label="Total views" value={perf(t.views)} />
          <Kpi label="Engagement rate" value={p.has_data && p.engagement_rate_pct != null ? `${p.engagement_rate_pct}%` : "—"} hint="(likes+comments+shares+saves) ÷ reach" />
          <Kpi label="Shares" value={perf(t.shares)} />
          <Kpi label="Saves" value={perf(t.saved)} />
          <Kpi label="Follower growth" value={p.follower_growth != null ? (p.follower_growth >= 0 ? "+" : "") + fmtNum(p.follower_growth) : "—"} hint={p.followers != null ? `${fmtNum(p.followers)} followers` : undefined} />
        </div>
      </Card>
      <Card title="Recent reels" actions={<Link href="/approvals" className="btn sm">Approval queue →</Link>}>
        {!data?.recent_reels?.length ? (
          <Empty>No reels yet. Open <Link href="/series">Series &amp; Episodes</Link> and generate the first one.</Empty>
        ) : (
          <div className="reels-grid">
            {data.recent_reels.map((r: any) => (
              <Link key={r.id} href={`/reels/${r.id}`} className="reel-tile">
                {r.cover_url ? <img className="thumb" src={r.cover_url} alt="" /> : <div className="thumb" />}
                <div className="row gap"><Badge value={r.status} /><span className="muted small">{r.series.code} · E{r.episode.number}</span></div>
                <div className="t">{r.title || r.episode.title}</div>
                <div className="muted small">{fmtDate(r.updated_at)}</div>
              </Link>
            ))}
          </div>
        )}
      </Card>
    </>
  );
}
