"use client";

import Link from "next/link";
import { createContext, ReactNode, useContext, useEffect, useRef, useState } from "react";
import { API, api, getToken, useApi } from "@/lib/api";
import { ActionButton, Badge, Empty } from "@/components/ui";
import { Icon } from "@/components/icons";

export const FORMATS: [string, string, string, string][] = [
  ["reel", "AI Reel / Video", "A story with scenes, voice, music and subtitles", "reel"],
  ["image", "AI Image", "One picture or several versions. No script needed", "image"],
  ["carousel", "Carousel", "Swipeable slides with accurate text", "carousel"],
  ["story", "Instagram Story", "A few full-screen frames", "story"],
  ["package", "Complete Content Package", "Reel, picture, carousel, story and captions from one idea", "package"],
];
export const EXAMPLES = [
  "Create a cinematic Reel about Mumbai from the 1990s to today.", "Create an emotional story about India’s independence.", "Generate a motivational Reel about entrepreneurship.",
  "Create an educational video about artificial intelligence.", "Generate a professional image about fintech innovation.", "Create a promotional video for my business.",
];
export const STEPS: Record<string, [string, string][]> = {
  reel: [["brief", "Brief"], ["research", "Research"], ["story", "Story"], ["storyboard", "Storyboard"], ["media", "Media"], ["editor", "Edit"], ["preview", "Preview"]],
  carousel: [["brief", "Brief"], ["research", "Research"], ["story", "Story"], ["storyboard", "Slides"], ["media", "Pictures"], ["preview", "Preview"]],
  image: [["brief", "Brief"], ["image", "Pictures"]],
  package: [["brief", "Brief"], ["research", "Research"], ["package", "Package"]],
};
STEPS.story = STEPS.carousel;

export const usd = (n: number | null | undefined) => (n == null ? "price unknown" : n < 0.01 ? "under $0.01" : `about $${n.toFixed(2)}`);
/** Small amounts keep enough digits to be more than "$0.00". */
export const money = (n: number) => (n > 0 && n < 0.01 ? "under $0.01" : `$${n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`);
export const secs = (n: number) => `${Number(n.toFixed(1))} s`;
export const post = (path: string, json: any = {}) => api(`/api/studio/${path}`, { method: "POST", json });

export function useOptions() {
  return useApi("/api/studio/options").data;
}

export function FormatCards({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return (
    <div className="formats" role="group" aria-label="What to make">
      {FORMATS.map(([k, name, hint, icon]) => (
        <button type="button" key={k} className="format" aria-pressed={value === k} onClick={() => onChange(k)}><Icon name={icon} /><b>{name}</b><span>{hint}</span></button>
      ))}
    </div>
  );
}

/** Saves when you leave the field. Changes made elsewhere show up unless you are typing. */
export function Saved({ label, value, onSave, rows, type = "text", max, hint }: { label: string; value: any; onSave: (v: string) => Promise<any>; rows?: number; type?: string; max?: number; hint?: string }) {
  const [v, setV] = useState(String(value ?? ""));
  const [state, setState] = useState("");
  const focus = useRef(false);
  useEffect(() => { if (!focus.current) setV(String(value ?? "")); }, [value]);
  const save = async () => {
    focus.current = false;
    if (v === String(value ?? "")) return;
    setState("Saving…");
    try { await onSave(v); setState("Saved"); setTimeout(() => setState(""), 1800); } catch (e: any) { setState(e.message); }
  };
  const props = { value: v, maxLength: max, onFocus: () => { focus.current = true; }, onBlur: save, onChange: (e: any) => setV(e.target.value) };
  return (
    <label><span>{label}{state && <> · <span className={state === "Saved" || state === "Saving…" ? "saved" : "field-err"} role="status">{state}</span></>}</span>
      {rows ? <textarea rows={rows} {...props} /> : <input type={type} step={type === "number" ? 0.5 : undefined} {...props} />}
      {hint && <span className="field-hint">{hint}</span>}
    </label>
  );
}

export function Select({ label, value, options, onChange }: { label: string; value: any; options: Record<string, string> | string[]; onChange: (v: string) => any }) {
  const rows = Array.isArray(options) ? options.map((o) => [o, o.replace(/^./, (c) => c.toUpperCase())]) : Object.entries(options);
  return <label>{label}<select value={value} onChange={(e) => onChange(e.target.value)}>{rows.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>;
}

export async function upload(file: File, fields: Record<string, string | number | undefined>) {
  const f = new FormData();
  f.append("file", file);
  for (const [k, v] of Object.entries(fields)) if (v !== undefined) f.append(k, String(v));
  return api("/api/studio/uploads", { method: "POST", body: f });
}

/** Upload button. The first upload in a visit asks about rights. */
export function Upload({ children, accept, fields, onDone, kind = "sm" }: { children: ReactNode; accept: string; fields: Record<string, string | number | undefined>; onDone: (m: any) => any; kind?: string }) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  return (
    <span className="action">
      <span className="filebtn">
        <span className={`btn ${kind}`}>{busy ? "Uploading…" : children}</span>
        <input type="file" accept={accept} disabled={busy} aria-label={typeof children === "string" ? children : "Upload"} onChange={async (e) => {
          const file = e.target.files?.[0];
          e.target.value = "";
          if (!file) return;
          if (!sessionStorage.getItem("tm_rights") && !window.confirm("Do you own the files you upload here, or have permission to use them?")) return;
          sessionStorage.setItem("tm_rights", "1");
          setBusy(true); setErr("");
          try { await onDone(await upload(file, { rights: "true", ...fields })); } catch (x: any) { setErr(x.message); } finally { setBusy(false); }
        }} />
      </span>
      {err && <span className="err-inline" role="alert">{err}</span>}
    </span>
  );
}

export function Dialog({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => { ref.current?.showModal(); }, []);
  return (
    <dialog ref={ref} onClose={onClose} onClick={(e) => { if (e.target === ref.current) ref.current?.close(); }} aria-label={title}>
      <div className="card-h"><h2>{title}</h2><button className="btn sm" onClick={() => ref.current?.close()}>Close</button></div>
      {children}
    </dialog>
  );
}

/** Real photographs from Wikimedia Commons with licences that allow use. */
export function Archive({ query, sceneId, projectId, onDone, onClose }: { query: string; sceneId?: number; projectId?: number; onDone: () => void; onClose: () => void }) {
  const [q, setQ] = useState(query);
  const [ask, setAsk] = useState(query);
  const { data, error, loading } = useApi(ask.length > 1 ? `/api/studio/archive?q=${encodeURIComponent(ask)}` : null);
  return (
    <Dialog title="Archive photos" onClose={onClose}>
      <form className="row gap" onSubmit={(e) => { e.preventDefault(); setAsk(q.trim()); }}>
        <input value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search for a photo" style={{ maxWidth: 420 }} /><button className="btn primary">Search</button>
      </form>
      <p className="small muted">Real photographs from Wikimedia Commons that may be reused. Check that a photo shows what you need. Its credit is added for you.</p>
      {error && <div className="alert bad">{error}</div>}
      {loading && <p><span className="spinner" /> Searching…</p>}
      {data && !data.items.length && <Empty>No reusable photos found. Try fewer or different words.</Empty>}
      <div className="gallery">{data?.items.map((m: any) => (
        <div key={m.page_id} className="col">
          <img className="pic" src={m.thumb} alt={m.title} loading="lazy" />
          <span className="small"><a href={m.page} target="_blank" rel="noreferrer">{m.title}</a><br /><span className="muted">{m.author} · {m.license}{m.share_alike && " (share alike)"}</span></span>
          <ActionButton kind="sm" onClick={async () => { await post("archive", { page_id: m.page_id, scene_id: sceneId, project_id: projectId }); onDone(); onClose(); }}>Use this photo</ActionButton>
        </div>))}</div>
    </Dialog>
  );
}

/** Text and binary answers for previews (voice, pictures with text). */
export async function blobUrl(path: string, json: any): Promise<string> {
  const t = getToken();
  const r = await fetch(`${API}/api/studio/${path}`, { method: "POST", headers: { "Content-Type": "application/json", ...(t ? { Authorization: `Bearer ${t}` } : {}) }, body: JSON.stringify(json) });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? "That didn't work");
  return URL.createObjectURL(await r.blob());
}

export function ProjectTiles({ items }: { items: any[] }) {
  return (
    <div className="tiles">{items.map((p) => (
      <Link key={p.id} href={`/projects/${p.id}/${p.step}`} className="tile">
        <div className="frame">{p.thumb ? <img src={p.thumb} alt="" loading="lazy" /> : <Icon name={FORMATS.find((f) => f[0] === p.format)?.[3] ?? "folder"} />}</div>
        <b>{p.title}</b>
        <span className="row gap small muted">{p.format_label}{p.finished ? <Badge value="finished" tone="good" /> : <span>Next: {(STEPS[p.format].find((s) => s[0] === p.step)?.[1] ?? p.step).toLowerCase()}</span>}</span>
      </Link>))}
    </div>
  );
}

// ---------------------------------------------------------------- the open project, shared by its screens
type Ctx = { p: any; o: any; busy: boolean; reload: () => Promise<void>; patch: (json: any) => Promise<void>; run: (path: string, json?: any) => Promise<void>; set: (p: any) => void };
export const ProjectContext = createContext<Ctx | null>(null);
export const useProject = () => useContext(ProjectContext)!;

/** A paid step: shows the estimate first, starts only after a yes. */
export function PaidButton({ what, sceneIds, children, kind = "", disabled }: { what: "images" | "clips" | "voices"; sceneIds?: number[]; children: ReactNode; kind?: string; disabled?: boolean }) {
  const { p, busy, run } = useProject();
  return (
    <ActionButton kind={kind} disabled={busy || disabled} onClick={async () => {
      const e = await post(`projects/${p.id}/estimate`, { what, scene_ids: sceneIds ?? null });
      if (!e.count) throw new Error(what === "clips" ? "Every scene with a picture already has a clip." : "Nothing is missing. Use the button on a scene to make it again.");
      if (!window.confirm(`Make ${e.detail} with ${e.engine}?\nEstimated cost: ${usd(e.usd)}. ${e.note}`)) return;
      await run("media", { what, scene_ids: sceneIds ?? null });
    }}>{children}</ActionButton>
  );
}
