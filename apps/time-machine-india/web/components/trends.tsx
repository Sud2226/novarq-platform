"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { api, fmtDate, fmtNum, useApi } from "@/lib/api";
import { ActionButton, Badge, Card, Empty, ErrorBox } from "@/components/ui";

export const SOURCE: Record<string, string> = {
  google_trends: "Google Trends", wikipedia: "Wikipedia", onthisday: "On this day", youtube: "YouTube", instagram: "Instagram", x: "X", reddit: "Reddit", news: "News", manual: "Added by hand",
};
export const GEO: Record<string, string> = { IN: "India", "IN-MH": "Maharashtra", "IN-MH-MUMBAI": "Mumbai", "LANG-MR": "Marathi readers", GLOBAL: "Worldwide" };
const BASIS: Record<string, [string, string]> = {
  measured: ["measured", "good"], rule: ["fixed rule", "muted"], ai_estimate: ["AI estimate", "info"], not_measured: ["no data yet", "warn"],
};

export function Basis({ value }: { value: string }) {
  const [text, tone] = BASIS[value] ?? [value, "muted"];
  return <Badge value={text} tone={tone} />;
}

export function Score({ score, band, adjustment }: { score: number; band: string; adjustment?: number }) {
  const tone = score >= 75 ? "good" : score >= 60 ? "info" : score >= 40 ? "warn" : "muted";
  return (
    <div className="score">
      <b>{Math.floor(score)}</b>
      <span className="small muted">/100</span>
      <Badge value={band} tone={tone} />
      {!!adjustment && <span className="small muted" title="From your own past results">{adjustment > 0 ? "+" : ""}{adjustment} from your results</span>}
    </div>
  );
}

/** Follows a background job until it ends, then calls onDone. */
export function useJob(onDone: () => void, base = "/api/trends/jobs/") {
  const [id, setId] = useState<number | null>(null);
  const [job, setJob] = useState<any>(null);
  const done = useRef(onDone);
  done.current = onDone;
  useEffect(() => {
    if (!id) return;
    let stop = false;
    const tick = async () => {
      try {
        const j = await api(`${base}${id}`);
        if (stop) return;
        setJob(j);
        if (["done", "failed"].includes(j.status)) {
          setId(null);
          done.current();
          return;
        }
      } catch {}
      if (!stop) setTimeout(tick, 2500);
    };
    tick();
    return () => { stop = true; };
  }, [id, base]);
  return { start: (jobId: number) => { setJob({ status: "queued", log: [] }); setId(jobId); }, job, busy: id !== null };
}

export function JobLine({ job }: { job: any }) {
  if (!job) return null;
  const last = job.log?.[job.log.length - 1];
  if (job.status === "failed") return <div className="alert bad" role="status">{job.error.replace(/^\w+: /, "") || "This didn't finish."}</div>;
  if (job.status === "done") return <div className="alert good" role="status">{last || "Done."}</div>;
  return <div className="alert info" role="status"><span className="spinner" /> {job.status === "queued" ? "Waiting for the worker. A reel being rendered finishes first." : last || "Working…"}</div>;
}

export function TopicTable({ items, onChange }: { items: any[]; onChange: () => void }) {
  return (
    <table className="stack">
      <thead><tr><th>Topic</th><th>Score</th><th>Growth</th><th>Seen on</th><th>Found</th><th /></tr></thead>
      <tbody>
        {items.map((t) => (
          <tr key={t.id}>
            <td data-l="Topic">
              <Link href={`/trends/topic/${t.id}`}><b>{t.title}</b></Link>
              <div className="small muted">{t.category_label}{t.era && ` · ${t.era}`}{t.indicators[0] && ` · ${t.indicators[0]}`}</div>
              {t.sensitive_reason && <Badge value={`sensitive: ${t.sensitive_reason}`} tone="bad" />}
            </td>
            <td data-l="Score"><Score score={t.score} band={t.band} adjustment={t.adjustment} /></td>
            <td data-l="Growth" className="small">{t.growth.text}</td>
            <td data-l="Seen on" className="small">{t.platforms.map((p: string) => SOURCE[p] ?? p).join(", ")}<div className="muted">{t.geos.map((g: string) => GEO[g] ?? g).join(", ")}</div></td>
            <td data-l="Found" className="small">{fmtDate(t.first_seen, false)}</td>
            <td><div className="row gap">
              <Link className="btn sm primary" href={`/trends/studio?topic=${t.id}`}>Create</Link>
              <ActionButton kind="sm ghost" onClick={async () => { await api(`/api/trends/topics/${t.id}`, { method: "PATCH", json: { status: "dismissed" } }); onChange(); }}>Dismiss</ActionButton>
            </div></td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function TopicList({ title, view, empty, size = 20, extra = "", actions }: { title: string; view: string; empty: string; size?: number; extra?: string; actions?: React.ReactNode }) {
  const [page, setPage] = useState(1);
  const r = useApi(`/api/trends/topics?view=${view}&page=${page}&page_size=${size}${extra}`);
  const pages = r.data ? Math.ceil(r.data.total / size) : 1;
  return (
    <Card title={title} actions={actions}>
      <ErrorBox error={r.error} />
      {!r.data ? (r.loading && <div className="skeleton" />) : !r.data.items.length ? <Empty>{empty}</Empty> : <TopicTable items={r.data.items} onChange={r.reload} />}
      {pages > 1 && (
        <div className="row gap" style={{ marginTop: 14 }}>
          <button className="btn sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
          <span className="small muted">Page {page} of {pages} · {fmtNum(r.data.total)} topics</span>
          <button className="btn sm" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</button>
        </div>
      )}
    </Card>
  );
}

export function Spark({ points }: { points: number[] }) {
  if (points.length < 2) return null;
  const max = Math.max(...points), min = Math.min(...points), span = max - min || 1;
  const d = points.map((p, i) => `${(i / (points.length - 1)) * 118 + 1},${27 - ((p - min) / span) * 24}`).join(" ");
  return <svg width="120" height="30" viewBox="0 0 120 30" role="img" aria-label={`From ${fmtNum(points[0])} to ${fmtNum(points[points.length - 1])}`}><polyline points={d} fill="none" stroke="var(--teal)" strokeWidth="2" strokeLinejoin="round" /></svg>;
}

export function SourceNotice({ s }: { s: any }) {
  if (!s || s.state === "working") return null;
  return (
    <div className="alert warn">
      <b>{s.state === "error" ? `${s.name} isn't answering` : s.state === "not_tested" ? `${s.name} hasn't been read yet` : `${s.name} isn't connected`}</b>
      <p className="small">{s.last_message || (s.needs ? `Needs: ${s.needs}.` : "Run research to read it.")} {s.limits}</p>
      <Link href="/trends/settings">Open Research Settings</Link>
    </div>
  );
}
