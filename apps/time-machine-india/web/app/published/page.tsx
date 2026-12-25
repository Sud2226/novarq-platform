"use client";

import Link from "next/link";
import { useState } from "react";
import { fmtDate, fmtNum, useApi } from "@/lib/api";
import { Card, Empty, ErrorBox, PageHead } from "@/components/ui";
import { Plat } from "@/components/social";

export default function Published() {
  const [f, setF] = useState({ days: "90", platform: "" });
  const { data, error } = useApi(`/api/social/analytics?days=${f.days}${f.platform ? `&platform=${f.platform}` : ""}`);
  return (
    <>
      <PageHead title="Published content" sub="Everything this app has posted, on every account." actions={<Link className="btn" href="/analytics">See results</Link>} />
      <ErrorBox error={error} />
      <Card actions={<><select value={f.platform} aria-label="Platform" style={{ width: 150 }} onChange={(e) => setF({ ...f, platform: e.target.value })}><option value="">All platforms</option><option value="instagram">Instagram</option><option value="youtube">YouTube</option><option value="facebook">Facebook</option></select>
        <select value={f.days} aria-label="Period" style={{ width: 150 }} onChange={(e) => setF({ ...f, days: e.target.value })}><option value="30">Last 30 days</option><option value="90">Last 90 days</option><option value="365">Last year</option></select></>} title="Posts">
        {data && !data.posts.length ? <Empty>Nothing published in this period. Start in the <Link href="/publish">Publishing Studio</Link>.</Empty> : (
          <table className="stack"><thead><tr><th>Post</th><th>Account</th><th>Published</th><th>Views</th><th /></tr></thead><tbody>{data?.posts.map((x: any) => (
            <tr key={x.id}><td data-l="Post"><Link href={x.link}><b>{x.title}</b></Link></td><td data-l="Account"><span className="row gap"><Plat name={x.platform} />{x.account}</span></td><td data-l="Published">{fmtDate(x.published_at)}</td><td data-l="Views">{!x.updated_at ? "Not collected yet" : x.metrics.views == null ? "Not provided" : fmtNum(x.metrics.views)}</td><td>{x.permalink && <a className="btn sm" href={x.permalink} target="_blank" rel="noreferrer">View</a>}</td></tr>))}</tbody></table>)}
      </Card>
    </>
  );
}
