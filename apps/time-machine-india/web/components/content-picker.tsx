"use client";

import Link from "next/link";
import { useRef, useState } from "react";
import { API, api, getToken, useApi } from "@/lib/api";
import { ActionButton, Card, Empty, ErrorBox } from "@/components/ui";
import { Icon } from "@/components/icons";
import { social, useSocial } from "@/components/social";

const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));

/** Sends a large video in pieces. A dropped connection continues where it stopped. */
function BigUpload({ o, onDone }: { o: any; onDone: (id: number) => void }) {
  const [state, setState] = useState("");
  const [pct, setPct] = useState(0);
  const [err, setErr] = useState("");
  const [rights, setRights] = useState(false);
  const stop = useRef(false);
  const send = async (file: File) => {
    setErr(""); setPct(0); stop.current = false;
    if (file.size > o.max_upload_mb * 1e6) { setErr(`Videos can be up to ${o.max_upload_mb.toLocaleString("en-IN")} MB.`); return; }
    try {
      setState("Uploading");
      const { id, piece } = await social("uploads", { name: file.name, size: file.size, rights: true });
      let at = 0, tries = 0;
      while (at < file.size) {
        if (stop.current) { setState(""); return; }
        try {
          const t = getToken();
          const r = await fetch(`${API}/api/social/uploads/${id}?offset=${at}`, { method: "PUT", body: file.slice(at, at + piece), headers: { "Content-Type": "application/octet-stream", ...(t ? { Authorization: `Bearer ${t}` } : {}) } });
          if (r.status >= 500) throw new TypeError("retry");
          const d = await r.json();
          if (!r.ok) throw new Error(d.detail);
          at = d.received; tries = 0;
          setPct(Math.round((100 * at) / file.size));
        } catch (e) {
          if (!(e instanceof TypeError) || ++tries > 8) throw e instanceof TypeError ? new Error("The connection was lost. Choose the file again to retry.") : e;
          await wait(1500 * tries);
        }
      }
      setState("Checking the video");
      const { job_id } = await social(`uploads/${id}/finish`);
      for (;;) {
        await wait(2000);
        const j = await api(`/api/social/jobs/${job_id}`);
        if (j.status === "failed") throw new Error(j.error);
        if (j.status === "done") { onDone(j.media_id); return; }
      }
    } catch (e: any) { setErr(e.message); } finally { setState(""); }
  };
  return (
    <div className="col">
      <label className="check"><input type="checkbox" checked={rights} onChange={(e) => setRights(e.target.checked)} />I own this video or have permission to publish it</label>
      {state ? <div className="alert info" role="status"><span className="spinner" /> {state}{state === "Uploading" && ` ${pct}%`} <button className="btn sm ghost" onClick={() => { stop.current = true; }}>Stop</button><div className="bar-track"><i style={{ width: `${pct}%` }} /></div></div>
        : <span className="filebtn" style={{ opacity: rights ? 1 : 0.5 }}><span className="btn primary">Choose a video</span><input type="file" accept="video/*" disabled={!rights} aria-label="Choose a video" onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) send(f); }} /></span>}
      <span className="small muted">Up to {(o.max_upload_mb / 1000).toLocaleString("en-IN")} GB, any length. Keep this page open while it uploads.</span>
      {err && <div className="alert bad" role="alert">{err}</div>}
    </div>
  );
}

export default function ContentPicker({ onPick }: { onPick: (source: any) => Promise<any> }) {
  const [tab, setTab] = useState("projects");
  const [q, setQ] = useState("");
  const [many, setMany] = useState<number[]>([]);
  const o = useSocial();
  const { data, error } = useApi(`/api/social/content?q=${encodeURIComponent(q)}`);
  const rows = (data?.items ?? []).filter((x: any) => x.group === tab);
  return (
    <Card title="What do you want to post?">
      <div className="tabs" role="tablist">{[["projects", "Finished projects"], ["images", "Pictures"], ["videos", "Uploaded videos"]].map(([k, l]) => <button key={k} role="tab" aria-selected={tab === k} onClick={() => { setTab(k); setMany([]); }}>{l}</button>)}<Link href="/create">Make something new</Link></div>
      <ErrorBox error={error} />
      {tab === "videos" && o && <div style={{ marginBottom: 18 }}><BigUpload o={o} onDone={(id) => onPick({ type: "media", ids: [id] })} /></div>}
      <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search" aria-label="Search your content" style={{ maxWidth: 320, marginBottom: 14 }} />
      {tab === "images" && <p className="small muted" style={{ marginTop: 0 }}>Choose one picture, or 2 to 10 for a carousel.</p>}
      {data && !rows.length && <Empty>{tab === "projects" ? "No finished videos or slides yet." : tab === "images" ? "No pictures yet." : "No uploaded videos yet."}</Empty>}
      <div className="tiles">{rows.map((x: any) => {
        const inner = <><span className="frame">{x.thumb ? <img src={x.thumb} alt="" loading="lazy" /> : <Icon name="reel" />}</span><b>{x.title}</b><span className="small muted">{x.what}</span></>;
        const n = many.indexOf(x.media_id);
        return tab === "images" ? <button key={x.media_id} className="tile pick" aria-pressed={n >= 0} style={{ color: "var(--text)", font: "inherit", textAlign: "left", padding: 4 }} onClick={() => setMany(n >= 0 ? many.filter((i) => i !== x.media_id) : [...many, x.media_id].slice(0, 10))}>{inner}{n >= 0 && many.length > 1 && <span className="small">Picture {n + 1}</span>}</button>
          : <div key={JSON.stringify(x.source)} className="tile">{inner}<ActionButton kind="sm primary" onClick={() => onPick(x.source)}>Post this</ActionButton></div>;
      })}</div>
      {many.length > 0 && <div className="row gap" style={{ marginTop: 16 }}><ActionButton kind="primary" onClick={() => onPick({ type: "media", ids: many })}>{many.length === 1 ? "Post this picture" : `Post these ${many.length} pictures`}</ActionButton><button className="btn ghost" onClick={() => setMany([])}>Clear</button></div>}
    </Card>
  );
}
