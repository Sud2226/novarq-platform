"use client";

import { useState } from "react";
import { PageHead } from "@/components/ui";
import { TopicList } from "@/components/trends";
import { fmtDate, fmtNum, useApi } from "@/lib/api";
import { Badge, Card, Empty } from "@/components/ui";

const TABS: [string, string, string][] = [
  ["india", "National", "No national topics yet. Run research on the dashboard."], ["maharashtra", "Maharashtra", "No Maharashtra topics yet."],
  ["mumbai", "Mumbai", "No Mumbai topics yet. Google has no city feed; connect X in Research Settings for Mumbai trends."], ["regional", "Regional culture", "No regional topics yet."], ["search", "Searches", "No trending searches yet."],
];

function Videos() {
  const r = useApi("/api/trends/topics?view=videos&sort=recent&page_size=30");
  return (
    <Card title="YouTube in India" actions={<span className="small muted">Numbers exactly as YouTube reports them. They aren&apos;t part of any score.</span>}>
      {!r.data?.items.length ? <Empty>{r.loading ? "Loading…" : "Nothing yet. Add a YouTube key in Research Settings."}</Empty> : (
        <table className="stack"><thead><tr><th>Video</th><th>Views</th><th>Likes</th><th>Published</th></tr></thead><tbody>
          {r.data.items.map((t: any) => <tr key={t.id}><td data-l="Video"><a href={t.video.url} target="_blank" rel="noreferrer">{t.title}</a> {t.video.short && <Badge value="short" tone="info" />}<div className="small muted">{t.video.channel}{t.video.query && ` · found with “${t.video.query}”`}</div></td>
            <td data-l="Views">{fmtNum(t.video.views)}</td><td data-l="Likes">{fmtNum(t.video.likes)}</td><td data-l="Published" className="small">{fmtDate(t.video.published_at, false)}</td></tr>)}
        </tbody></table>
      )}
    </Card>
  );
}

export default function India() {
  const [tab, setTab] = useState("india");
  const t = TABS.find((x) => x[0] === tab)!;
  return (
    <>
      <PageHead title="India trending" sub="What people in India are searching for and reading right now." />
      <div className="chips" style={{ marginBottom: 16 }}>{TABS.map(([k, l]) => <button key={k} className={`chip ${k === tab ? "on" : ""}`} onClick={() => setTab(k)}>{l}</button>)}</div>
      <TopicList key={tab} title={t[1]} view={tab} empty={t[2]} />
      <Videos />
    </>
  );
}

