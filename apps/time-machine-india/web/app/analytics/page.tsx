"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { fmtDate, fmtNum, useApi } from "@/lib/api";
import { ActionButton, Badge, Card, Empty, ErrorBox, PageHead } from "@/components/ui";
import { useJob } from "@/components/trends";
import { Face, Plat, social, useSocial } from "@/components/social";

const NAMES: Record<string, string> = { views: "Views", reach: "Reach", likes: "Likes", comments: "Comments", shares: "Shares", saves: "Saves", engagement: "Engagement", watch_minutes: "Watch minutes", average_watch_seconds: "Average watch time", subscribers_gained: "Subscribers gained", impressions: "Impressions", click_rate: "Click-through rate",
  views_day: "Views, last day", reach_day: "Reach, last day", engagement_day: "Engagement, last day", video_views_day: "Video views, last day", views_28: "Views, 28 days", watch_minutes_28: "Watch minutes, 28 days", average_watch_seconds_28: "Average watch time, 28 days", subscribers_gained_28: "Subscribers gained, 28 days" };
const val = (k: string, v: any) => (v == null ? <span className="muted" title="The platform doesn't give this number for this account or post">Not provided</span> : k.startsWith("average_watch") ? `${fmtNum(Math.round(v))} s` : k === "click_rate" ? `${v}%` : fmtNum(Math.round(v)));

function Spark({ rows }: { rows: any[] }) {
  const v = rows.filter((r) => r.followers != null).map((r) => r.followers);
  if (v.length < 3) return <p className="small muted">Follower history starts now and shows after three days.</p>;
  const lo = Math.min(...v), hi = Math.max(...v), y = (n: number) => 40 - (36 * (n - lo)) / (hi - lo || 1);
  return <svg className="spark" viewBox="0 0 100 44" preserveAspectRatio="none" role="img" aria-label={`Followers from ${fmtNum(v[0])} to ${fmtNum(v[v.length - 1])}`}><path d={v.map((n, i) => `${i ? "L" : "M"}${(100 * i) / (v.length - 1)} ${y(n)}`).join(" ")} /></svg>;
}

function Results({ f, set }: { f: any; set: (x: any) => void }) {
  const o = useSocial();
  const accounts = useApi("/api/social/accounts").data?.items ?? [];
  const range = f.days === "custom" ? (f.from ? `from=${f.from}${f.to ? `&to=${f.to}` : ""}` : "days=28") : `days=${f.days}`;
  const { data, error, reload } = useApi(`/api/social/analytics?${range}${f.platform ? `&platform=${f.platform}` : ""}${f.account ? `&account_id=${f.account}` : ""}`);
  const job = useJob(reload, "/api/social/jobs/");
  const [sort, setSort] = useState("published_at");
  if (!data || !o) return <ErrorBox error={error} />;
  const one = f.platform || data.accounts.find((a: any) => String(a.id) === f.account)?.platform;
  const cols: string[] = one ? data.metrics[one] : ["views", "likes", "comments", "shares"];
  const posts = [...data.posts].sort((a, b) => (sort === "published_at" ? (a.published_at < b.published_at ? 1 : -1) : (b.metrics[sort] ?? -1) - (a.metrics[sort] ?? -1)));
  return (
    <>
      <Card><div className="row gap">
        <select value={f.platform} aria-label="Platform" style={{ width: 150 }} onChange={(e) => set({ ...f, platform: e.target.value, account: "" })}><option value="">All platforms</option>{Object.entries(o.labels).map(([k, l]: any) => <option key={k} value={k}>{l}</option>)}</select>
        <select value={f.account} aria-label="Account" style={{ width: 210 }} onChange={(e) => set({ ...f, account: e.target.value })}><option value="">All accounts</option>{accounts.filter((a: any) => !f.platform || a.platform === f.platform).map((a: any) => <option key={a.id} value={a.id}>{a.label || a.name} ({a.platform_label})</option>)}</select>
        <select value={f.days} aria-label="Period" style={{ width: 150 }} onChange={(e) => set({ ...f, days: e.target.value })}><option value="7">Last 7 days</option><option value="28">Last 28 days</option><option value="90">Last 90 days</option><option value="365">Last year</option><option value="custom">Choose dates</option></select>
        {f.days === "custom" && <><input type="date" aria-label="From" value={f.from} style={{ width: 160 }} onChange={(e) => set({ ...f, from: e.target.value })} /><input type="date" aria-label="To" value={f.to} style={{ width: 160 }} onChange={(e) => set({ ...f, to: e.target.value })} /></>}
        <span className="right"><ActionButton kind="sm" disabled={job.busy} onClick={async () => job.start((await social("analytics/refresh")).job_id)}>{job.busy ? "Updating…" : "Update numbers"}</ActionButton></span>
      </div>{job.job?.status === "failed" && <p className="field-err">{job.job.error}</p>}</Card>
      {!data.accounts.length && <Empty>No accounts yet. <Link href="/accounts">Connect one</Link></Empty>}
      <div className="acc-grid" style={{ marginBottom: 18 }}>{data.accounts.map((a: any) => (
        <div className="card" key={a.id}>
          <div className="who"><Face a={a} /><div><b>{a.name}</b><span className="small muted">{a.updated_at ? `Updated ${fmtDate(a.updated_at)}` : "Not updated yet"}</span></div></div>
          {a.error && <div className="alert warn small" style={{ margin: 0 }}>{a.error}</div>}
          <div className="row" style={{ gap: 26 }}><div><div className="kpi-v">{a.followers == null ? "–" : fmtNum(a.followers)}</div><div className="small muted">{a.platform === "youtube" ? "Subscribers" : "Followers"}</div></div><div><div className="kpi-v">{a.growth == null ? "–" : `${a.growth > 0 ? "+" : ""}${fmtNum(a.growth)}`}</div><div className="small muted">{a.growth == null ? "Growth needs two days" : "In this period"}</div></div></div>
          <Spark rows={a.series} />
          <dl className="facts small">{Object.entries(a.latest).filter(([k]) => NAMES[k]).map(([k, v]) => <div key={k}><dt>{NAMES[k]}</dt><dd>{val(k, v)}</dd></div>)}</dl>
          <div className="small"><b>{a.posts} {a.posts === 1 ? "post" : "posts"} from this app</b>{a.counted > 0 && <dl className="facts small" style={{ marginTop: 6 }}>{Object.entries(a.totals).map(([k, v]) => <div key={k}><dt>{NAMES[k]}</dt><dd>{val(k, v)}</dd></div>)}</dl>}</div>
        </div>))}</div>
      {data.formats.length > 1 && <Card title="Average views by format"><table><thead><tr><th>Platform</th><th>Format</th><th>Posts</th><th>Average views</th></tr></thead><tbody>{data.formats.map((x: any) => <tr key={x.platform + x.format}><td><Plat name={x.platform} /></td><td>{x.label}</td><td>{x.posts}</td><td>{fmtNum(x.average_views)}</td></tr>)}</tbody></table><p className="small muted">Each platform counts a view its own way, so compare formats within one platform.</p></Card>}
      <Card title="Posts" actions={<select value={sort} aria-label="Sort by" style={{ width: 190 }} onChange={(e) => setSort(e.target.value)}><option value="published_at">Newest first</option>{cols.map((c) => <option key={c} value={c}>Most {NAMES[c].toLowerCase()}</option>)}</select>}>
        {!posts.length ? <Empty>Nothing published in this period.</Empty> : <table className="stack"><thead><tr><th>Post</th><th>Published</th>{cols.map((c) => <th key={c}>{NAMES[c]}</th>)}</tr></thead><tbody>{posts.map((x: any) => (
          <tr key={x.id}><td data-l="Post"><span className="row gap" style={{ flexWrap: "nowrap" }}><Plat name={x.platform} /><span><Link href={x.link}><b>{x.title}</b></Link><br /><span className="small muted">{x.account}{x.permalink && <> · <a href={x.permalink} target="_blank" rel="noreferrer">View</a></>}</span></span></span></td><td data-l="Published">{fmtDate(x.published_at, false)}</td>
            {cols.map((c) => <td key={c} data-l={NAMES[c]}>{x.updated_at ? val(c, x.metrics[c]) : <span className="muted">Waiting</span>}</td>)}</tr>))}</tbody></table>}
        <p className="small muted">“Not provided” means the platform doesn’t give that number; it isn’t zero. Numbers update every six hours.</p>
      </Card>
    </>
  );
}

function Manager() {
  const { data: m, error } = useApi("/api/social/manager");
  const [advice, setAdvice] = useState<any>(null);
  const [report, setReport] = useState<any>(null);
  if (!m) return <ErrorBox error={error} />;
  const r = report ?? m.reports[0];
  const line = (x: any) => <li key={x.title + x.account}><Link href={x.link}>{x.title}</Link> <span className="small muted">{x.account}: {fmtNum(x.views)} views, usually {fmtNum(x.usual)}</span></li>;
  return (
    <>
      <Card title="What to post next" actions={<ActionButton kind="primary" disabled={!m.ai} onClick={async () => setAdvice(await social("manager/advice"))}>{advice ? "Ask again" : "Ask the AI manager"}</ActionButton>}>
        {!m.ai && <p className="muted">Needs an AI provider for text. The facts below work without one.</p>}
        {!advice && m.ai && <p className="small muted" style={{ margin: 0 }}>It reads your results of the last {m.days} days and the topics from AI Trend Intelligence. It uses one text request and makes no promises about reach.</p>}
        {advice && <>{advice.summary && <p style={{ marginTop: 0 }}>{advice.summary}</p>}{advice.next.map((x: any) => <div className="part" key={x.idea}><b>{x.idea}</b><p className="small muted" style={{ margin: "4px 0" }}>{x.why}</p><div className="row gap">{x.platforms.map((z: string) => <Badge key={z} value={z} />)}<Link className="btn sm" href="/create" onClick={() => sessionStorage.setItem("tm_idea", x.idea)}>Create it</Link></div></div>)}
          {advice.improve.length > 0 && <><h3 style={{ marginTop: 16 }}>Improve</h3><ul className="plain">{advice.improve.map((x: any) => <li key={x.title}><b>{x.title}</b>: {x.advice}</li>)}</ul></>}</>}
      </Card>
      <Card title="Best times to post"><p className="small muted" style={{ marginTop: 0 }}>From your own posts only.</p>{m.accounts.map((a: any) => <div className="part" key={a.id}><span className="row gap"><Plat name={a.platform} /><b>{a.name}</b></span>{a.best_times.ready ? <ul className="plain">{a.best_times.slots.map((s: any) => <li key={s.days + s.from}>{s.days}, {s.from} to {s.to}: {fmtNum(s.average_views)} views on average, {s.posts} posts</li>)}</ul> : <p className="small muted" style={{ margin: "4px 0 0" }}>{a.best_times.reason}.</p>}</div>)}</Card>
      <div className="grid g2">
        <Card title="Did better than usual">{m.top.length ? <ul className="plain">{m.top.map(line)}</ul> : <Empty>Needs at least 5 posts with results on one account.</Empty>}</Card>
        <Card title="Did worse than usual">{m.under.length ? <ul className="plain">{m.under.map(line)}</ul> : <Empty>{m.accounts.some((a: any) => a.with_results >= 5) ? "Nothing stands out." : "Needs at least 5 posts with results on one account."}</Empty>}</Card>
      </div>
      {m.formats.length > 0 && <Card title="Best formats"><ul className="plain">{m.formats.map((x: any) => <li key={x.account}><b>{x.account}</b>: {x.best} averages {fmtNum(x.average_views)} views over {x.posts} posts. {x.next} averages {fmtNum(x.next_average)}.</li>)}</ul></Card>}
      {m.repurpose.length > 0 && <Card title="Use it again elsewhere"><ul className="plain">{m.repurpose.map((x: any) => <li key={x.publication_id}><Link href={`/publish/${x.publication_id}`}>{x.title}</Link> is on {x.on.join(" and ")}, but not on {x.missing.join(" or ")}.</li>)}</ul></Card>}
      <Card title="Weekly report" actions={<><ActionButton kind="sm" onClick={async () => setReport(await social("manager/report"))}>Last 7 days</ActionButton>{m.reports.length > 0 && <select aria-label="Earlier reports" style={{ width: 190 }} onChange={(e) => setReport(m.reports[+e.target.value])}>{m.reports.map((x: any, i: number) => <option key={x.id} value={i}>Week of {x.week}</option>)}</select>}</>}>
        {!r ? <p className="muted">A report is made every Monday morning.</p> : <><p style={{ marginTop: 0 }}>{r.from} to {r.to}</p><table className="stack"><thead><tr><th>Account</th><th>Posts</th><th>Views on them</th><th>Week before</th><th>Follower change</th></tr></thead><tbody>{r.accounts.map((a: any) => <tr key={a.platform + a.name}><td data-l="Account"><span className="row gap"><Plat name={a.platform} />{a.name}</span></td><td data-l="Posts">{a.posts}</td><td data-l="Views">{val("views", a.views)}</td><td data-l="Week before">{a.posts_before} posts, {a.views_before == null ? "no views collected" : `${fmtNum(a.views_before)} views`}</td><td data-l="Follower change">{val("growth", a.growth)}</td></tr>)}</tbody></table>
          {r.best.length > 0 && <><h3 style={{ marginTop: 16 }}>Most viewed</h3><ol className="plain">{r.best.map((x: any) => <li key={x.link}><Link href={x.link}>{x.title}</Link> <span className="small muted">{x.account}, {fmtNum(x.views)} views</span></li>)}</ol></>}
          {r.failed.length > 0 && <><h3 style={{ marginTop: 16 }}>Not posted</h3><ul className="plain">{r.failed.map((x: any) => <li key={x.link + x.account}><Link href={x.link}>{x.title}</Link>, {x.account}: {x.error}</li>)}</ul></>}</>}
      </Card>
    </>
  );
}

function Inner() {
  const q = useSearchParams();
  const [tab, setTab] = useState(q.get("tab") === "manager" ? "manager" : "results");
  const [f, setF] = useState({ days: "28", platform: "", account: q.get("account") ?? "", from: "", to: "" });
  return (
    <>
      <div className="tabs" role="tablist"><button role="tab" aria-selected={tab === "results"} onClick={() => setTab("results")}>Results</button><button role="tab" aria-selected={tab === "manager"} onClick={() => setTab("manager")}>AI social media manager</button><Link href="/analytics/series">Nostalgia series</Link></div>
      {tab === "results" ? <Results f={f} set={setF} /> : <Manager />}
    </>
  );
}

export default function Analytics() {
  return <><PageHead title="Analytics" sub="Real numbers from each platform’s own API. Nothing is estimated." /><Suspense><Inner /></Suspense></>;
}
