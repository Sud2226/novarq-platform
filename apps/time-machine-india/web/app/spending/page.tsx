"use client";

import Link from "next/link";
import { useState } from "react";
import { fmtDate, fmtNum, useApi } from "@/lib/api";
import { Card, Empty, ErrorBox, Kpi, PageHead } from "@/components/ui";
import { money } from "@/components/studio";

const KIND: Record<string, string> = { text: "Writing", image: "Pictures", video: "Video clips", voice: "Voice" };
const today = () => new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });
const back = (n: number) => new Date(Date.now() - n * 864e5).toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });

function Split({ title, rows, names }: { title: string; rows: any[]; names?: Record<string, string> }) {
  const top = Math.max(...rows.map((r) => r.usd), 0.0001);
  return (
    <Card title={title}>{rows.map((r) => (
      <div className="part" key={r.key}>
        <div className="row" style={{ justifyContent: "space-between", gap: 10 }}><b>{names?.[r.key] ?? r.label}</b><b>{money(r.usd)}</b></div>
        <div className="bar-track" aria-hidden="true"><i style={{ width: `${(100 * r.usd) / top}%` }} /></div>
        <span className="small muted">{fmtNum(r.calls)} {r.calls === 1 ? "request" : "requests"}{r.failed > 0 && `, ${fmtNum(r.failed)} failed`}{r.unknown > 0 && `, ${fmtNum(r.unknown)} with unknown price`}</span>
      </div>))}</Card>
  );
}

export default function Spending() {
  const [period, setPeriod] = useState("all");
  const [from, setFrom] = useState(back(30));
  const [to, setTo] = useState(today());
  const month = today().slice(0, 8) + "01";
  const q = { all: "", month: `?from=${month}`, "30": `?from=${back(29)}`, custom: from && to ? `?from=${from}&to=${to}` : "" }[period];
  const { data: d, error } = useApi(`/api/studio/spending${q}`);
  if (!d) return error ? <ErrorBox error={error} /> : <div className="skeleton" />;
  const top = Math.max(...d.months.map((m: any) => m.usd), 0.0001);
  return (
    <>
      <PageHead title="API spending" sub="What this app has spent on outside AI services, in US dollars." actions={<Link className="btn" href="/settings/ai">Providers and prices</Link>} />
      <ErrorBox error={error} />
      <div className="kpis">
        <Kpi label="Total spent" value={money(d.total_usd)} hint={d.since ? `Since ${fmtDate(d.since, false)}` : "Nothing spent yet"} />
        <Kpi label="This month" value={money(d.month_usd)} />
        <Kpi label="Last month" value={money(d.last_month_usd)} />
        <Kpi label="Today" value={money(d.today_usd)} />
        {d.budget_usd > 0 && <Kpi label="Studio limit this month" value={money(d.budget_usd)} hint={`${money(d.budget_used_usd)} used`} />}
      </div>
      {d.months.length > 1 && <Card title="By month">{d.months.map((m: any) => <div key={m.month} className="row" style={{ gap: 12, flexWrap: "nowrap", padding: "5px 0" }}><span className="small" style={{ width: 78 }}>{new Date(`${m.month}-01T00:00:00Z`).toLocaleDateString("en-IN", { month: "short", year: "numeric", timeZone: "UTC" })}</span><div className="bar-track grow" style={{ margin: 0 }} aria-hidden="true"><i style={{ width: `${(100 * m.usd) / top}%` }} /></div><b className="small" style={{ width: 76, textAlign: "right" }}>{money(m.usd)}</b></div>)}</Card>}
      <div className="row gap" style={{ marginBottom: 16 }}>
        <select value={period} aria-label="Period" style={{ width: 170 }} onChange={(e) => setPeriod(e.target.value)}><option value="all">All time</option><option value="month">This month</option><option value="30">Last 30 days</option><option value="custom">Choose dates</option></select>
        {period === "custom" && <><input type="date" aria-label="From" value={from} style={{ width: 160 }} onChange={(e) => setFrom(e.target.value)} /><input type="date" aria-label="To" value={to} style={{ width: 160 }} onChange={(e) => setTo(e.target.value)} /></>}
        <span>Spent in this period: <b>{money(d.period_usd)}</b></span>
      </div>
      {!d.services.length ? <Empty>No paid requests in this period.</Empty> : <>
        <div className="grid g3"><Split title="By company" rows={d.companies} /><Split title="By part of the app" rows={d.areas} /><Split title="By use" rows={d.kinds} names={KIND} /></div>
        <Card title="Every service">
          <table className="stack"><thead><tr><th>Service</th><th>Use</th><th>Requests</th><th>Amount</th><th>Cost</th></tr></thead><tbody>{d.services.map((s: any) => (
            <tr key={s.provider + s.kind + s.unit}><td data-l="Service"><b>{s.company}</b><div className="small muted mono">{s.provider.split(":").slice(1).join(":")}</div></td><td data-l="Use">{KIND[s.kind] ?? s.kind}</td><td data-l="Requests">{fmtNum(s.calls)}</td>
              <td data-l="Amount">{["second", "character"].includes(s.unit) ? `${fmtNum(Math.round(s.units))} ${s.unit}s` : "—"}</td><td data-l="Cost">{s.unknown === s.calls ? "Price unknown" : money(s.usd)}</td></tr>))}</tbody></table>
        </Card></>}
      <Card title="How this is counted">
        <ul className="plain">
          <li>{money(d.reported_usd)} of the {money(d.period_usd)} in this period is the exact cost the provider reported. The rest is estimated from list prices.</li>
          {d.unknown > 0 && <li>{fmtNum(d.unknown)} {d.unknown === 1 ? "request has" : "requests have"} no known price and {d.unknown === 1 ? "isn’t" : "aren’t"} in the total.</li>}
          <li>Writing and voice for nostalgia reels and trend research were not recorded before this page was added, so older totals are too low.</li>
          <li>Tax, currency fees and monthly plans, such as an ElevenLabs subscription, are not included. Your provider’s bill is the final word.</li>
          <li>YouTube, Instagram, Facebook, Google Trends and Wikipedia don’t charge this app.</li>
        </ul>
      </Card>
    </>
  );
}
