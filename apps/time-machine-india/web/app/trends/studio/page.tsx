"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { api, useApi } from "@/lib/api";
import { ActionButton, Badge, Card, Empty, ErrorBox, PageHead } from "@/components/ui";
import { JobLine, Score, useJob } from "@/components/trends";
import Draft from "@/components/draft";

function MakeReel({ t, reload }: { t: any; reload: () => void }) {
  const ok = t.facts.filter((f: any) => f.status === "verified");
  const wait = t.facts.filter((f: any) => f.status !== "verified");
  const [pick, setPick] = useState<string[] | null>(null);
  const [lang, setLang] = useState("en");
  const chosen = pick ?? ok.slice(0, 5).map((f: any) => f.id);
  const job = useJob(reload);
  return (
    <Card title="Make the reel">
      <p className="small muted" style={{ marginTop: 0 }}>A reel uses 4 to 6 verified facts, so nothing invented reaches your followers. It then waits for your approval like every other reel.</p>
      {wait.length > 0 && <div className="grid">{wait.map((f: any) => (
        <div className="fact" key={f.id}><b>{f.year} · {f.title}</b><p>{f.claim}</p><p className="small muted">{f.verification_note}</p>
          {f.sources.map((s: any) => <a key={s.url} className="small" href={s.url} target="_blank" rel="noreferrer">Read the source: {s.title || s.url}</a>)}
          <div className="row gap" style={{ marginTop: 8 }}>
            <ActionButton kind="sm good" onClick={async () => { const editor = window.prompt("Your name, as the person who checked this fact:"); if (!editor) return; await api(`/api/facts/${f.id}/verify`, { method: "POST", json: { editor } }); reload(); }}>I checked it: verify</ActionButton>
            <ActionButton kind="sm danger" onClick={async () => { await api(`/api/facts/${f.id}/reject`, { method: "POST", json: { editor: "editor" } }); reload(); }}>Reject</ActionButton>
          </div></div>))}</div>}
      {ok.map((f: any) => <label className="check" key={f.id} style={{ marginTop: 8 }}><input type="checkbox" checked={chosen.includes(f.id)} onChange={(e) => setPick(e.target.checked ? [...chosen, f.id] : chosen.filter((x: string) => x !== f.id))} />{f.year}: {f.claim}</label>)}
      <JobLine job={job.job} />
      <div className="row gap" style={{ marginTop: 14 }}>
        <ActionButton disabled={job.busy} onClick={async () => job.start((await api(`/api/trends/topics/${t.id}/facts`, { method: "POST" })).job_id)}>Find facts to check</ActionButton>
        <select aria-label="Reel language" value={lang} onChange={(e) => setLang(e.target.value)} style={{ width: 130 }}><option value="en">English</option><option value="hi">Hindi</option><option value="mr">Marathi</option></select>
        <ActionButton kind="primary" disabled={chosen.length < 4 || chosen.length > 6} confirm="Start this reel? Pictures, video and voice may cost money with your AI providers." onClick={async () => {
          const draft = t.content.find((c: any) => c.format === "reel" && c.language === lang);
          await api(`/api/trends/topics/${t.id}/reel`, { method: "POST", json: { fact_ids: chosen, language: lang, content_id: draft?.id ?? null } });
          reload();
        }}>Start reel ({chosen.length} facts)</ActionButton>
        <Link className="small" href="/research">Add facts by hand</Link>
      </div>
      {t.reels.map((r: any) => <p key={r.id} className="small"><Link href={`/reels/${r.id}`}>Open reel {r.id}</Link> <Badge value={r.status} /></p>)}
    </Card>
  );
}

function Studio() {
  const id = useSearchParams().get("topic");
  const t = useApi(id ? `/api/trends/topics/${id}` : null);
  const list = useApi(id ? null : "/api/trends/content?page_size=50");
  const f = useApi("/api/trends/formats");
  const [pick, setPick] = useState<string[]>(["reel"]);
  const [lang, setLang] = useState("en");
  const [style, setStyle] = useState("warm");
  const job = useJob(t.reload);
  if (!id) return (
    <>
      <PageHead title="Trend content" sub="Every draft made from a trend." />
      <ErrorBox error={list.error} />
      {list.data && !list.data.items.length && <Empty>No drafts yet. Open <Link href="/trends">Viral dashboard</Link> and click Create next to a topic.</Empty>}
      {list.data?.items.map((i: any) => <div key={i.id}><p style={{ marginBottom: 6 }}><Link href={`/trends/studio?topic=${i.topic_id}`}>{i.topic}</Link></p><Draft item={i} onChange={list.reload} /></div>)}
    </>
  );
  const d = t.data;
  const all = f.data?.formats.map((x: any) => x.key) ?? [];
  const make = async (formats: string[]) => job.start((await api(`/api/trends/topics/${id}/generate`, { method: "POST", json: { formats, language: lang, style } })).job_id);
  return (
    <>
      <PageHead title={d?.title ?? "Create content"} sub={d?.angle} actions={d && <Link className="btn" href={`/trends/topic/${id}`}>Why this topic</Link>} />
      <ErrorBox error={t.error} />
      {d?.sensitive_reason && <div className="alert bad">This topic is marked sensitive: {d.sensitive_reason}. Content can&apos;t be made from it unless a manager clears the mark on the topic page.</div>}
      {d && <Card title="Write drafts" actions={<Score score={d.score} band={d.band} />}>
        {f.data && !f.data.ai_ready && <div className="alert warn">Writing needs an AI key (xAI, Anthropic or OpenAI). Add one on the server, then reload.</div>}
        <div className="chips">{f.data?.formats.map((x: any) => <button key={x.key} aria-pressed={pick.includes(x.key)} className={`chip ${pick.includes(x.key) ? "on" : ""}`} onClick={() => setPick(pick.includes(x.key) ? pick.filter((p) => p !== x.key) : [...pick, x.key])}>{x.label}</button>)}</div>
        <div className="form f2" style={{ marginTop: 14 }}>
          <label>Language<select value={lang} onChange={(e) => setLang(e.target.value)}>{Object.entries(f.data?.languages ?? {}).map(([k, l]) => <option key={k} value={k}>{String(l)}</option>)}</select></label>
          <label>Style<select value={style} onChange={(e) => setStyle(e.target.value)}>{Object.entries(f.data?.styles ?? {}).map(([k, l]) => <option key={k} value={k}>{String(l)}</option>)}</select></label>
        </div>
        <div className="row gap" style={{ marginTop: 14 }}>
          <ActionButton kind="primary" disabled={!pick.length || job.busy || !f.data?.ai_ready} onClick={() => make(pick)}>Write selected</ActionButton>
          <ActionButton disabled={job.busy || !f.data?.ai_ready} onClick={() => make(all)}>Write complete package</ActionButton>
        </div>
        <div style={{ marginTop: 14 }}><JobLine job={job.job} /></div>
      </Card>}
      {d && <MakeReel t={d} reload={t.reload} />}
      {d?.content.map((i: any) => <Draft key={`${i.id}-${i.updated_at}`} item={i} onChange={t.reload} />)}
    </>
  );
}

export default function Page() {
  return <Suspense><Studio /></Suspense>;
}
