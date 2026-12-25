"use client";

import { useState } from "react";
import { api, fmtDate, fmtNum, useApi } from "@/lib/api";
import { ActionButton, Badge, Card, ErrorBox, PageHead } from "@/components/ui";
import { JobLine, useJob } from "@/components/trends";

const STATE: Record<string, [string, string]> = { working: ["working", "good"], error: ["problem", "bad"], not_connected: ["not connected", "muted"], not_tested: ["not tried yet", "warn"] };
const every = (m: number) => (m % 1440 === 0 ? `${m / 1440} day${m === 1440 ? "" : "s"}` : m % 60 === 0 ? `${m / 60} hour${m === 60 ? "" : "s"}` : `${m} minutes`);

function Source({ s }: { s: any }) {
  const [res, setRes] = useState<any>(null);
  const [t, tone] = STATE[s.state];
  return (
    <div className="fact">
      <div className="row gap"><b>{s.name}</b><Badge value={t} tone={tone} /><span className="right"><ActionButton kind="sm" onClick={async () => setRes(await api(`/api/trends/sources/${s.key}/test`, { method: "POST" }))}>Test</ActionButton></span></div>
      <p className="small">{s.provides}</p>
      {s.needs && !s.configured && <p className="small">Needs: <span className="mono">{s.needs}</span></p>}
      {s.limits && <p className="small muted">{s.limits}</p>}
      {(res?.message || s.last_message) && <p className="small" style={{ color: res?.ok ? "var(--good)" : "var(--warn)" }}>{res?.message || s.last_message}</p>}
      <p className="small muted">Last read {fmtDate(s.last_success)}{s.units_today > 0 && ` · ${fmtNum(s.units_today)} units today`}</p>
    </div>
  );
}

function Logs() {
  const [kind, setKind] = useState("research");
  const l = useApi(`/api/trends/logs?kind=${kind}&page_size=15`);
  return <Card title="Activity" actions={<div className="chips">{[["research", "Research"], ["audit", "Who changed what"]].map(([k, n]) => <button key={k} className={`chip ${k === kind ? "on" : ""}`} onClick={() => setKind(k)}>{n}</button>)}</div>}>
    <table><tbody>{l.data?.items.map((r: any) => kind === "research" ? <tr key={r.id}><td className="small">{fmtDate(r.at)}</td><td>{r.source}</td><td><Badge value={r.status} tone={r.status === "ok" ? "good" : r.status === "error" ? "bad" : "muted"} /></td><td className="small">{r.message || `${r.items} items`}</td></tr>
      : <tr key={r.id}><td className="small">{fmtDate(r.at)}</td><td>{r.actor}</td><td>{r.action?.replace(/_/g, " ")}</td><td className="small">{r.target}</td></tr>)}</tbody></table></Card>;
}

export default function ResearchSettings() {
  const d = useApi("/api/trends/settings");
  const s = d.data;
  const [text, setText] = useState("");
  const [w, setW] = useState({ term: "", wiki_title: "", project: "en.wikipedia", category: "memories_90s" });
  const job = useJob(d.reload);
  const put = async (json: any) => { await api("/api/trends/settings", { method: "PUT", json }); setText(""); d.reload(); };
  if (!s) return <><PageHead title="Research settings" /><ErrorBox error={d.error} /></>;
  return (
    <>
      <PageHead title="Research settings" sub="Sources, schedules and how much runs without you." />
      <ErrorBox error={d.error} />
      <Card title="Sources" actions={<span className="small muted">Keys are set on the server, never in the browser.</span>}><div className="grid g2">{s.sources.map((x: any) => <Source key={x.key} s={x} />)}</div></Card>
      <Card title="Schedules"><JobLine job={job.job} />
        <table className="stack"><thead><tr><th>Task</th><th>Every</th><th>Last run</th><th>Next</th><th /></tr></thead><tbody>{s.schedules.map((r: any) => (
          <tr key={r.key}><td data-l="Task">{r.label}<div className="small muted">{r.last_status === "failed" ? <span style={{ color: "var(--bad)" }}>{r.last_message}</span> : r.last_message}</div></td>
            <td data-l="Every"><select aria-label={`${r.label}: how often`} value={r.interval_minutes} onChange={async (e) => { await api(`/api/trends/schedules/${r.key}`, { method: "PATCH", json: { interval_minutes: Number(e.target.value) } }); d.reload(); }} style={{ width: 130 }}>{[...new Set([30, 60, 180, 360, 720, 1440, 10080, r.interval_minutes])].filter((m) => m >= r.minimum_minutes).sort((a, b) => a - b).map((m) => <option key={m} value={m}>{every(m)}</option>)}</select></td>
            <td data-l="Last run" className="small">{fmtDate(r.last_run_at)}</td><td data-l="Next" className="small">{r.enabled ? fmtDate(r.next_run_at) : "Off"}</td>
            <td><div className="row gap"><ActionButton kind="sm" disabled={job.busy} onClick={async () => job.start((await api(`/api/trends/schedules/${r.key}/run`, { method: "POST" })).job_id)}>Run now</ActionButton><ActionButton kind="sm ghost" onClick={async () => { await api(`/api/trends/schedules/${r.key}`, { method: "PATCH", json: { enabled: !r.enabled } }); d.reload(); }}>{r.enabled ? "Turn off" : "Turn on"}</ActionButton></div></td></tr>))}</tbody></table></Card>
      <Card title="Automation" actions={<Badge value={s.automation === "automatic" ? "automatic" : "you approve"} tone={s.automation === "automatic" ? "warn" : "good"} />}>
        <p className="small" style={{ marginTop: 0 }}>Automatic mode starts reels by itself, up to your daily limit, and only from topics that already have 4 facts verified by a person. Whether they then publish without you depends on your approval mode in Settings.</p>
        <div className="form f3">
          <label>Reels a day<select value={s.auto_reels_per_day} onChange={(e) => put({ auto_reels_per_day: Number(e.target.value) })}>{[1, 2, 3, 4, 5].map((n) => <option key={n}>{n}</option>)}</select></label>
          <label>Lowest score<select value={s.min_score} onChange={(e) => put({ min_score: Number(e.target.value) })}>{[...new Set([50, 60, 70, 80, s.min_score])].sort().map((n) => <option key={n}>{n}</option>)}</select></label>
          <label>Language<select value={s.language} onChange={(e) => put({ language: e.target.value })}><option value="en">English</option><option value="hi">Hindi</option><option value="mr">Marathi</option></select></label>
        </div>
        <div className="row gap" style={{ marginTop: 14 }}>{s.automation === "automatic" ? <ActionButton kind="good" onClick={() => put({ automation: "approval" })}>Go back to starting reels myself</ActionButton>
          : <><input aria-label="Confirmation" placeholder={`Type: ${s.confirm_text}`} value={text} onChange={(e) => setText(e.target.value)} style={{ maxWidth: 320 }} /><ActionButton kind="danger" disabled={text !== s.confirm_text} onClick={() => put({ automation: "automatic", confirm_text: text })}>Turn on automatic reels</ActionButton></>}</div>
        <p className="small muted">AI for research: {s.ai.ready ? s.ai.engine : "not connected"} · {s.ai.calls_today} of {s.ai.limit} calls today</p>
      </Card>
      <Card title="Nostalgia watchlist" actions={<span className="small muted">{s.watch.length} subjects checked for reading spikes</span>}>
        <div className="form f4"><label>Name<input value={w.term} onChange={(e) => setW({ ...w, term: e.target.value })} /></label><label>Exact Wikipedia title<input value={w.wiki_title} onChange={(e) => setW({ ...w, wiki_title: e.target.value })} /></label>
          <label>Wikipedia<select value={w.project} onChange={(e) => setW({ ...w, project: e.target.value })}><option value="en.wikipedia">English</option><option value="hi.wikipedia">Hindi</option><option value="mr.wikipedia">Marathi</option></select></label>
          <label>Category<select value={w.category} onChange={(e) => setW({ ...w, category: e.target.value })}>{Object.entries(s.categories).map(([k, l]) => <option key={k} value={k}>{String(l)}</option>)}</select></label></div>
        <div style={{ margin: "12px 0" }}><ActionButton kind="primary" disabled={!w.term || !w.wiki_title} onClick={async () => { await api("/api/trends/watch", { method: "POST", json: w }); setW({ ...w, term: "", wiki_title: "" }); d.reload(); }}>Watch</ActionButton></div>
        <div className="chips">{s.watch.map((x: any) => <button key={x.id} className="chip" style={x.last_error ? { borderColor: "var(--warn)" } : undefined} title={x.last_error || x.category_label} aria-label={`Stop watching ${x.term}`} onClick={async () => { if (window.confirm(`Stop watching ${x.term}?`)) { await api(`/api/trends/watch/${x.id}`, { method: "DELETE" }); d.reload(); } }}>{x.term}{x.last_error ? " (title not found)" : ""} ✕</button>)}</div>
      </Card>
      <Logs />
    </>
  );
}
