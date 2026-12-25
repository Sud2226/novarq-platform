"use client";

import Link from "next/link";
import { useState } from "react";
import { fmtDate, useApi } from "@/lib/api";
import { ActionButton, Badge, Card, ErrorBox, Kpi, PageHead } from "@/components/ui";
import { post } from "@/components/studio";

const KINDS: [string, string, string, string][] = [
  ["text", "Writing and research", "XAI_API_KEY, ANTHROPIC_API_KEY or OPENAI_API_KEY", "makes one small paid request"], ["image", "Pictures", "XAI_API_KEY or OPENAI_API_KEY", "makes one picture and costs its list price"],
  ["video", "AI video clips", "XAI_API_KEY with VIDEO_PROVIDER=xai", "checks the setting only, free"], ["voice", "Voice", "ELEVENLABS_API_KEY or OPENAI_API_KEY", "lists your voices, free"],
];

export default function AISettings() {
  const { data: u, error, reload } = useApi("/api/studio/usage");
  const [res, setRes] = useState<Record<string, any>>({});
  const price: Record<string, string> = u ? { image: u.prices.image_usd != null ? `$${u.prices.image_usd} a picture` : "", video: u.prices.clip_second_usd != null ? `$${u.prices.clip_second_usd} a second` : "", voice: u.prices.voice_1000_characters_usd != null ? `about $${u.prices.voice_1000_characters_usd} per 1,000 characters` : "", text: "a cent or two a request" } : {};
  return (
    <>
      <div className="crumbs"><Link href="/settings">Settings</Link> / AI providers and spending</div>
      <PageHead title="AI providers and spending" sub="Which services are connected, whether they answer, and what this month has cost." />
      <ErrorBox error={error} />
      {u && <>
        <Card title="Connected services">
          <table className="stack"><thead><tr><th>Used for</th><th>Service</th><th>List price</th><th>Test</th></tr></thead><tbody>{KINDS.map(([k, l, need, how]) => <tr key={k}>
            <td data-l="Used for"><b>{l}</b></td><td data-l="Service">{u.providers[k].ready ? <><Badge value="connected" tone="good" /> <span className="small mono">{u.providers[k].engine}</span></> : <><Badge value="not connected" tone="warn" /> <span className="small muted">Add {need} on the server</span></>}</td>
            <td data-l="List price" className="small">{u.providers[k].ready ? price[k] : "—"}</td>
            <td><ActionButton kind="sm" disabled={!u.providers[k].ready} confirm={k === "image" ? "This makes one real picture. Continue?" : undefined} onClick={async () => { const r = await post(`health/${k}`); setRes((x) => ({ ...x, [k]: r })); reload(); }}>Test</ActionButton><div className="small muted">{how}</div>{res[k] && <div className={`small ${res[k].ok ? "saved" : "field-err"}`} role="status">{res[k].message}</div>}</td></tr>)}</tbody></table>
          <p className="small muted">Keys are kept on the server and never sent to this page.</p>
        </Card>
        <div className="kpis">
          <Kpi label="Spent this month" value={`$${u.total_usd.toFixed(2)}`} hint={`Since ${fmtDate(u.since, false)}, studio only`} />
          <Kpi label="Monthly limit" value={u.budget_usd > 0 ? `$${u.budget_usd.toFixed(2)}` : "None"} hint="STUDIO_MONTHLY_BUDGET_USD on the server" />
          <Kpi label="Requests that failed" value={u.failed_calls} />
        </div>
        {u.rows.length > 0 && <Card title="This month by service"><table className="stack"><thead><tr><th>Service</th><th>Requests</th><th>Amount</th><th>Estimated</th><th>Reported by provider</th></tr></thead><tbody>
          {u.rows.map((r: any) => <tr key={r.kind + r.provider}><td data-l="Service">{r.provider}</td><td data-l="Requests">{r.calls}</td><td data-l="Amount">{r.unit === "call" ? "—" : `${Math.round(r.units).toLocaleString("en-IN")} ${r.unit}s`}</td><td data-l="Estimated">{r.estimated_usd != null ? `$${r.estimated_usd.toFixed(3)}` : "—"}</td><td data-l="Reported">{r.reported_usd != null ? `$${r.reported_usd.toFixed(3)}` : "—"}</td></tr>)}</tbody></table><p className="small muted">{u.note}</p></Card>}
        {u.recent_failures.length > 0 && <Card title="Latest failures"><ul className="plain">{u.recent_failures.map((f: any, i: number) => <li key={i}><span className="small muted">{fmtDate(f.at)} · {f.provider}</span><br />{f.message}</li>)}</ul></Card>}
      </>}
    </>
  );
}
