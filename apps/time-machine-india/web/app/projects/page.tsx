"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, fmtDate, useApi } from "@/lib/api";
import { ActionButton, Badge, Card, Empty, ErrorBox, PageHead } from "@/components/ui";
import { FORMATS, post, STEPS, useOptions } from "@/components/studio";
import { Icon } from "@/components/icons";
import Link from "next/link";

export default function Projects() {
  const router = useRouter();
  const o = useOptions();
  const [f, setF] = useState({ q: "", format: "", topic: "", state: "all", page: 1 });
  const q = new URLSearchParams(Object.entries(f).filter(([, v]) => v).map(([k, v]) => [k, String(v)]));
  const { data, error, reload } = useApi(`/api/studio/projects?${q}`);
  const set = (k: string, v: any) => setF({ ...f, page: 1, [k]: v });
  return (
    <>
      <PageHead title="My projects" sub="Drafts and finished work, kept with every version." actions={<Link className="btn primary" href="/create">New project</Link>} />
      <ErrorBox error={error} />
      <Card>
        <div className="form f4">
          <label>Search<input value={f.q} onChange={(e) => set("q", e.target.value)} placeholder="Title, idea or topic" /></label>
          <label>Type<select value={f.format} onChange={(e) => set("format", e.target.value)}><option value="">All types</option>{FORMATS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>
          <label>Topic<select value={f.topic} onChange={(e) => set("topic", e.target.value)}><option value="">All topics</option>{data?.topics.map((t: any) => <option key={t.topic} value={t.topic}>{t.topic} ({t.projects})</option>)}</select></label>
          <label>Status<select value={f.state} onChange={(e) => set("state", e.target.value)}><option value="all">All</option><option value="open">Drafts</option><option value="finished">Finished</option></select></label>
        </div>
      </Card>
      {data && !data.items.length && <Empty>Nothing here{f.q || f.format || f.topic || f.state !== "all" ? " with these filters" : " yet"}.</Empty>}
      <div className="tiles">{data?.items.map((p: any) => (
        <div key={p.id} className="tile">
          <Link href={`/projects/${p.id}/${p.step}`} className="tile">
            <div className="frame">{p.thumb ? <img src={p.thumb} alt="" loading="lazy" /> : <Icon name={FORMATS.find((x) => x[0] === p.format)?.[3] ?? "folder"} />}</div>
            <b>{p.title}</b>
          </Link>
          <span className="small muted">{p.format_label}{p.topic && ` · ${p.topic}`}<br />{fmtDate(p.updated_at)}</span>
          <span>{p.finished ? <Badge value="finished" tone="good" /> : <Badge value={`next: ${STEPS[p.format].find((s) => s[0] === p.step)?.[1].toLowerCase() ?? p.step}`} />}</span>
          <div className="scene-tools">
            <ActionButton kind="sm" onClick={async () => { await post(`projects/${p.id}/duplicate`); reload(); }}>Duplicate</ActionButton>
            <ActionButton kind="sm ghost" confirm={`Delete "${p.title}" with its pictures, videos and versions? This can't be undone.`} onClick={async () => { await api(`/api/studio/projects/${p.id}`, { method: "DELETE" }); reload(); }}>Delete</ActionButton>
          </div>
        </div>))}
      </div>
      {data && data.total > data.page_size && <div className="row gap" style={{ marginTop: 18 }}><button className="btn sm" disabled={f.page === 1} onClick={() => setF({ ...f, page: f.page - 1 })}>Previous</button><span className="small muted">Page {f.page} of {Math.ceil(data.total / data.page_size)}</span><button className="btn sm" disabled={f.page * data.page_size >= data.total} onClick={() => setF({ ...f, page: f.page + 1 })}>Next</button></div>}
      {o?.samples.length > 0 && <Card title="Samples" className="spaced">
        {o.samples.map((s: any) => <div key={s.key} className="row gap"><div className="grow"><b>{s.title}</b><div className="small muted">{s.description}</div></div>
          <ActionButton onClick={async () => { const p = await post(`samples/${s.key}`); router.push(`/projects/${p.id}/${p.step}`); }}>Open a copy</ActionButton></div>)}
      </Card>}
    </>
  );
}
