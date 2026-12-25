"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, useApi } from "@/lib/api";
import { ActionButton, Badge, Card, ErrorBox, PageHead } from "@/components/ui";

export default function SeriesPage() {
  const { data, error, reload } = useApi<any[]>("/api/series");
  const router = useRouter();
  const [newSeries, setNewSeries] = useState(false);
  return (
    <>
      <PageHead title="Series & episodes" sub="Each episode is generated from verified facts that match its years and categories (or facts you pin to it)."
        actions={<button className="btn" onClick={() => setNewSeries(!newSeries)}>+ New series</button>} />
      <ErrorBox error={error} />
      {newSeries && <NewSeries onDone={() => { setNewSeries(false); reload(); }} />}
      {(data ?? []).map((s) => (
        <Card key={s.id} title={<span style={{ color: s.color }}>{s.code} · {s.title}</span>} actions={<span className="muted small">{s.theme}</span>}>
          <table>
            <thead><tr><th>Part</th><th>Episode</th><th>Years</th><th>Pinned facts</th><th>Latest reel</th><th /></tr></thead>
            <tbody>
              {s.episodes.map((e: any) => (
                <tr key={e.id}>
                  <td className="mono">{String(e.number).padStart(2, "0")}</td>
                  <td><b>{e.title}</b>{e.brief && <div className="muted small">{e.brief}</div>}</td>
                  <td className="mono">{e.year_from ?? "—"}–{e.year_to ?? "—"}{e.focus_year ? ` (focus ${e.focus_year})` : ""}</td>
                  <td className="small">{e.fact_ids?.length ? e.fact_ids.length : <span className="muted">auto</span>}</td>
                  <td>{e.latest_reel ? <Link href={`/reels/${e.latest_reel.id}`}><Badge value={e.latest_reel.status} /> #{e.latest_reel.id}</Link> : <span className="muted small">none</span>}</td>
                  <td style={{ textAlign: "right" }}>
                    <ActionButton kind="sm primary" onClick={async () => {
                      const r = await api(`/api/episodes/${e.id}/generate`, { method: "POST" });
                      router.push(`/reels/${r.reel.id}`);
                    }}>{e.reel_count ? "Generate new take" : "Generate reel"}</ActionButton>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <NewEpisode seriesId={s.id} onDone={reload} />
        </Card>
      ))}
    </>
  );
}

function NewEpisode({ seriesId, onDone }: { seriesId: number; onDone: () => void }) {
  const [open, setOpen] = useState(false);
  const [v, setV] = useState<any>({ title: "", brief: "", focus_year: "", year_from: "", year_to: "", fact_ids: "" });
  if (!open) return <button className="btn sm ghost" style={{ marginTop: 10 }} onClick={() => setOpen(true)}>+ Add episode</button>;
  const set = (k: string) => (e: any) => setV({ ...v, [k]: e.target.value });
  const num = (x: string) => (x ? Number(x) : null);
  return (
    <div className="form f3" style={{ marginTop: 12 }}>
      <label>Title<input value={v.title} onChange={set("title")} /></label>
      <label>Brief<input value={v.brief} onChange={set("brief")} /></label>
      <label>Pinned fact ids (comma separated, optional)<input value={v.fact_ids} onChange={set("fact_ids")} /></label>
      <label>Focus year<input type="number" value={v.focus_year} onChange={set("focus_year")} /></label>
      <label>From year<input type="number" value={v.year_from} onChange={set("year_from")} /></label>
      <label>To year<input type="number" value={v.year_to} onChange={set("year_to")} /></label>
      <div className="row gap">
        <ActionButton kind="primary" onClick={async () => {
          await api(`/api/series/${seriesId}/episodes`, { method: "POST", json: {
            title: v.title, brief: v.brief, focus_year: num(v.focus_year), year_from: num(v.year_from), year_to: num(v.year_to),
            fact_ids: v.fact_ids.split(",").map((s: string) => s.trim()).filter(Boolean),
          } });
          setOpen(false);
          onDone();
        }}>Save episode</ActionButton>
        <button className="btn ghost" onClick={() => setOpen(false)}>Cancel</button>
      </div>
    </div>
  );
}

function NewSeries({ onDone }: { onDone: () => void }) {
  const [v, setV] = useState({ title: "", theme: "", categories: "technology, social", color: "#5dade2" });
  const set = (k: string) => (e: any) => setV({ ...v, [k]: e.target.value });
  return (
    <Card title="New series">
      <div className="form f4">
        <label>Title<input value={v.title} onChange={set("title")} /></label>
        <label>Theme<input value={v.theme} onChange={set("theme")} /></label>
        <label>Categories<input value={v.categories} onChange={set("categories")} /></label>
        <label>Colour<input type="color" value={v.color} onChange={set("color")} /></label>
      </div>
      <div style={{ marginTop: 12 }}>
        <ActionButton kind="primary" onClick={async () => {
          await api("/api/series", { method: "POST", json: { ...v, categories: v.categories.split(",").map((s) => s.trim()).filter(Boolean) } });
          onDone();
        }}>Create series</ActionButton>
      </div>
    </Card>
  );
}
