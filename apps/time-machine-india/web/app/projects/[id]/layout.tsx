"use client";

import Link from "next/link";
import { useParams, usePathname, useRouter } from "next/navigation";
import { ReactNode, useCallback, useEffect, useState } from "react";
import { api, fmtDate, useApi } from "@/lib/api";
import { ActionButton, Empty, ErrorBox } from "@/components/ui";
import { Dialog, post, ProjectContext, Saved, STEPS, useOptions } from "@/components/studio";

function Versions({ id, onClose, onBack }: { id: number; onClose: () => void; onBack: (p: any) => void }) {
  const { data, reload } = useApi<any[]>(`/api/studio/projects/${id}/versions`);
  return (
    <Dialog title="Versions" onClose={onClose}>
      <p className="small muted">A version is saved before every rewrite and with every finished video. Going back also saves where you are now.</p>
      <ActionButton kind="sm" onClick={async () => { const label = window.prompt("Name this version", "Before my changes"); if (label) { await post(`projects/${id}/versions`, { label }); reload(); } }}>Save a version now</ActionButton>
      {data && !data.length && <Empty>No versions yet.</Empty>}
      <table><tbody>{data?.map((v) => <tr key={v.id}><td><b>{v.label}</b><div className="small muted">{fmtDate(v.created_at)} · {v.scenes} scenes{v.created_by && ` · ${v.created_by}`}</div></td>
        <td style={{ textAlign: "right" }}><ActionButton kind="sm" confirm={`Go back to "${v.label}"?`} onClick={async () => { onBack(await post(`projects/${id}/versions/${v.id}/restore`)); onClose(); }}>Go back to this</ActionButton></td></tr>)}</tbody></table>
    </Dialog>
  );
}

export default function ProjectLayout({ children }: { children: ReactNode }) {
  const { id } = useParams<{ id: string }>();
  const here = usePathname().split("/").pop() ?? "";
  const router = useRouter();
  const o = useOptions();
  const [p, setP] = useState<any>(null);
  const [error, setError] = useState("");
  const [versions, setVersions] = useState(false);
  const reload = useCallback(async () => { try { setP(await api(`/api/studio/projects/${id}`)); setError(""); } catch (e: any) { setError(e.message); } }, [id]);
  useEffect(() => { reload(); }, [reload]);
  useEffect(() => { const el = document.querySelector(".stepper a[aria-current]"); if (el?.parentElement?.parentElement) el.parentElement.parentElement.scrollLeft = (el as HTMLElement).offsetLeft - 40; }, [here, p?.id]);
  const busy = ["queued", "running"].includes(p?.job?.status);
  useEffect(() => {
    if (!busy) return;
    const t = setInterval(reload, 2500);
    return () => clearInterval(t);
  }, [busy, reload]);
  if (!p || !o) return error ? <ErrorBox error={error} /> : <div className="skeleton" />;
  const ctx = {
    p, o, busy, reload, set: setP,
    patch: async (json: any) => setP(await api(`/api/studio/projects/${id}`, { method: "PATCH", json })),
    run: async (path: string, json: any = {}) => { await post(path.startsWith("/") ? path.slice(1) : `projects/${id}/${path}`, json); await reload(); },
  };
  const has = p.scenes.length > 0;
  const done: Record<string, boolean> = { brief: p.brief_status === "approved", research: ["approved", "skipped"].includes(p.research_status), story: !!p.story.concept || has, storyboard: has, media: has && p.scenes.every((s: any) => s.image || s.clip), editor: !!p.render, preview: !!p.render, image: !!p.thumb, package: p.children.some((c: any) => c.finished) };
  const open = (s: string) => s === "brief" || (p.brief_status === "approved" && (["research", "story", "image", "package"].includes(s) || (s === "storyboard" ? done.story || done.research : has)));
  return (
    <ProjectContext.Provider value={ctx}>
      <div className="crumbs"><Link href="/projects">My projects</Link> / {p.format_label}{p.parent_id && <> / <Link href={`/projects/${p.parent_id}`}>content package</Link></>}</div>
      <div className="project-head">
        <input className="title-input grow" key={p.title} defaultValue={p.title} aria-label="Project title" maxLength={200} onBlur={(e) => { if (e.target.value.trim() && e.target.value !== p.title) ctx.patch({ title: e.target.value }); }} />
        <div className="row gap">
          <span className="small muted" title="List prices or what the provider reported">Spent {p.spent_usd < 0.005 ? "nothing" : `about $${p.spent_usd.toFixed(2)}`}</span>
          <button className="btn sm" onClick={() => setVersions(true)}>Versions</button>
          <ActionButton kind="sm" onClick={async () => { const n = await post(`projects/${id}/duplicate`); router.push(`/projects/${n.id}/${n.step}`); }}>Duplicate</ActionButton>
        </div>
      </div>
      <ol className="stepper" aria-label="Steps">{STEPS[p.format].map(([k, l], i) => <li key={k}>{open(k)
        ? <Link href={`/projects/${id}/${k}`} className={done[k] ? "done" : ""} aria-current={here === k ? "step" : undefined}><i>{done[k] ? "✓" : i + 1}</i>{l}</Link>
        : <span className="off"><i>{i + 1}</i>{l}</span>}</li>)}</ol>
      <div aria-live="polite">
        {busy && <div className="alert info"><span className="spinner" /> {p.job.status === "queued" ? "Waiting for its turn. A video being made finishes first." : (p.job.message || "Working").replace(/^./, (c: string) => c.toUpperCase()) + "…"} <span className="muted small">You can leave this page.</span></div>}
        {p.job?.status === "failed" && <div className="alert bad">{p.job.error || "That didn't finish. Try again."}</div>}
      </div>
      {error && <div className="alert warn">Connection problem: {error}</div>}
      {children}
      {here === "brief" && <details className="more" style={{ marginTop: 18 }}><summary>Topic folder</summary><div style={{ maxWidth: 320 }}><Saved label="Group this project under" value={p.topic} onSave={(v) => ctx.patch({ topic: v })} max={120} /></div></details>}
      {versions && <Versions id={p.id} onClose={() => setVersions(false)} onBack={setP} />}
    </ProjectContext.Provider>
  );
}
