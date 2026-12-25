"use client";

import { useState } from "react";
import { api, fmtDate, fmtNum, useApi } from "@/lib/api";
import { ActionButton, Card, Empty, ErrorBox, PageHead } from "@/components/ui";
import { SourceNotice, TopicList } from "@/components/trends";

export default function InstagramTrends() {
  const d = useApi("/api/trends/instagram");
  const [tag, setTag] = useState("");
  const x = d.data;
  return (
    <>
      <PageHead title="Instagram trends" sub="Public posts under the hashtags you follow, through Meta's own API." />
      <ErrorBox error={d.error} />
      <SourceNotice s={x?.source} />
      <Card title="Hashtags you follow" actions={x && <span className="small muted">{x.queried_7d} of {x.limit_7d} different hashtags used in 7 days</span>}>
        <div className="row gap" style={{ marginBottom: 14 }}>
          <input aria-label="Hashtag" placeholder="#90skids" value={tag} onChange={(e) => setTag(e.target.value)} style={{ maxWidth: 260 }} />
          <ActionButton kind="primary" disabled={tag.length < 2} onClick={async () => { await api("/api/trends/hashtags", { method: "POST", json: { tag } }); setTag(""); d.reload(); }}>Follow</ActionButton>
        </div>
        <table className="stack"><thead><tr><th>Hashtag</th><th>Average likes and comments</th><th>Top posts</th><th>Checked</th><th /></tr></thead><tbody>
          {x?.hashtags.filter((h: any) => h.active).map((h: any) => (
            <tr key={h.id}><td data-l="Hashtag"><b>#{h.tag}</b>{h.last_error && <div className="small" style={{ color: "var(--warn)" }}>{h.last_error}</div>}</td>
              <td data-l="Average">{h.stats.avg_interactions !== undefined ? fmtNum(h.stats.avg_interactions) : "—"}</td>
              <td data-l="Top posts" className="small">{h.stats.top?.slice(0, 3).map((p: any) => <div key={p.permalink}><a href={p.permalink} target="_blank" rel="noreferrer">{p.caption || "Open post"}</a></div>) ?? "—"}</td>
              <td data-l="Checked" className="small">{fmtDate(h.last_queried_at)}</td>
              <td><ActionButton kind="sm ghost" onClick={async () => { await api(`/api/trends/hashtags/${h.id}`, { method: "DELETE" }); d.reload(); }}>Remove</ActionButton></td></tr>
          ))}
        </tbody></table>
      </Card>
      <Card title="Used together with them">
        {!x?.related.length ? <Empty>Related hashtags appear after Instagram has been read.</Empty> : <div className="chips">{x.related.map((r: any) => <button key={r.tag} className="chip" title={`In ${r.posts} top posts`} onClick={() => setTag(r.tag)}>#{r.tag} · {r.posts}</button>)}</div>}
      </Card>
      <TopicList title="Hashtag topics by score" view="instagram" empty="No hashtag results yet." size={10} />
      <div className="alert info"><b>Trending audio</b><p className="small">{x?.audio}</p></div>
    </>
  );
}
