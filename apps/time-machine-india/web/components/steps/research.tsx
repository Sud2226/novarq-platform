"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api";
import { ActionButton, Badge, Card, Empty } from "@/components/ui";
import { useProject } from "@/components/studio";

export default function Research() {
  const { p, busy, run, set } = useProject();
  const router = useRouter();
  const [claim, setClaim] = useState("");
  const [url, setUrl] = useState("");
  const r = p.research ?? {};
  const facts = r.facts ?? [];
  const send = async (json: any) => set(await api(`/api/studio/projects/${p.id}/research`, { method: "PATCH", json }));
  const decide = async (json: any) => { await send(json); router.push(`/projects/${p.id}/${p.format === "package" ? "package" : p.scenes.length ? "storyboard" : "story"}`); };
  const toggle = (i: number) => send({ use: facts.map((f: any, j: number) => ((j === i ? !f.use : f.use) ? j : -1)).filter((j: number) => j >= 0) });
  return (
    <div className="two">
      <div>
        {r.summary && <Card title="What the sources say"><p style={{ margin: 0 }}>{r.summary}</p>{r.engine === "sample" && <p className="small muted">Written by hand for the sample. Open the sources to check it, or run the research yourself.</p>}</Card>}
        <Card title="Facts" actions={p.research_status !== "none" && <Badge value={{ draft: "waiting for you", approved: "approved", skipped: "not used" }[p.research_status as string] ?? p.research_status} tone={p.research_status === "approved" ? "good" : "warn"} />}>
          {!facts.length ? <Empty>{busy ? "Reading sources…" : "No facts yet. Run the research, or add a fact with its source."}</Empty> : facts.map((f: any, i: number) => (
            <div className="part" key={i}>
              <label className="check"><input type="checkbox" checked={!!f.use} onChange={() => toggle(i)} /><b>{f.claim}</b></label>
              {f.quote && <p className="small muted" style={{ margin: "4px 0 4px 24px" }}>Source sentence: “{f.quote}”</p>}
              <a className="small" style={{ marginLeft: 24 }} href={f.url} target="_blank" rel="noreferrer">{f.source}</a>
            </div>))}
          {r.dropped > 0 && <p className="small muted">{r.dropped} more {r.dropped === 1 ? "claim was" : "claims were"} left out because the source didn't contain the exact words or numbers.</p>}
        </Card>
        {(r.conflicts?.length > 0 || r.gaps?.length > 0) && <Card title="Needs care">
          {r.conflicts?.length > 0 && <><b className="small">Sources disagree</b><ul className="plain">{r.conflicts.map((x: string) => <li key={x}>{x}</li>)}</ul></>}
          {r.gaps?.length > 0 && <><b className="small">Not settled by the sources</b><ul className="plain">{r.gaps.map((x: string) => <li key={x}>{x}</li>)}</ul></>}
        </Card>}
        {r.headlines?.length > 0 && <Card title="Current headlines"><p className="small muted" style={{ marginTop: 0 }}>Headlines only. To use one as a fact, read the story and add it below.</p><ul className="plain">{r.headlines.map((h: any) => <li key={h.url}><a href={h.url} target="_blank" rel="noreferrer">{h.title}</a></li>)}</ul></Card>}
      </div>
      <div>
        <Card title="Your decision">
          <p className="small muted" style={{ marginTop: 0 }}>{p.brief.needs_research ? "This subject states facts. The story may only use the ones you tick and approve." : "This idea doesn't depend on facts. Research is optional."}</p>
          <div className="col">
            <ActionButton kind="primary" disabled={busy || !facts.some((f: any) => f.use)} onClick={() => decide({ approve: true })}>Approve these facts</ActionButton>
            <ActionButton kind={facts.length ? "" : "primary"} disabled={busy} onClick={() => run("research")}>{r.summary ? "Research again" : "Run the research"}</ActionButton>
            <ActionButton kind="ghost" disabled={busy} onClick={() => decide({ skip: true })}>Continue without factual claims</ActionButton>
          </div>
          <p className="small muted">Reads Wikipedia articles in full, plus current news headlines when they matter.</p>
          {r.notes?.map((n: string) => <p className="small field-err" key={n}>{n}</p>)}
        </Card>
        <Card title="Add a fact">
          <div className="form">
            <label>The fact, in one sentence<textarea value={claim} maxLength={400} onChange={(e) => setClaim(e.target.value)} /></label>
            <label>Link to its source<input type="url" value={url} placeholder="https://" onChange={(e) => setUrl(e.target.value)} /></label>
            <ActionButton disabled={claim.trim().length < 5 || !/^https?:\/\/\S+$/.test(url)} onClick={async () => { await send({ add: { claim, url } }); setClaim(""); setUrl(""); }}>Add</ActionButton>
          </div>
        </Card>
      </div>
    </div>
  );
}
