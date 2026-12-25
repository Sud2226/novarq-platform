"use client";

import Link from "next/link";
import { useState } from "react";
import { ActionButton, Card } from "@/components/ui";
import { Saved, secs, useProject } from "@/components/studio";

export default function Story() {
  const { p, busy, run, patch } = useProject();
  const [feedback, setFeedback] = useState("");
  const s = p.story ?? {};
  const slides = p.format !== "reel";
  const save = (k: string) => (v: string) => patch({ story: { [k]: v } });
  if (!s.concept && !p.scenes.length) return busy ? <div className="skeleton" style={{ height: 320 }} /> : (
    <Card title={slides ? "Write the slides" : "Write the story"}>
      <p style={{ marginTop: 0 }}>{p.brief.fields?.concept}</p>
      {p.brief.needs_research && !["approved", "skipped"].includes(p.research_status) ? <div className="alert warn">Check the facts first. <Link href={`/projects/${p.id}/research`}>Go to research</Link></div>
        : <div className="row gap"><ActionButton kind="primary" onClick={() => run("story")}>{slides ? "Write the slides" : "Write the story and storyboard"}</ActionButton><Link className="btn ghost" href={`/projects/${p.id}/storyboard`}>Write it myself</Link></div>}
      <p className="small muted">Uses one text request{p.config.duration && !slides ? ` for a ${p.config.duration}-second video` : ""}. No pictures are made yet.</p>
    </Card>
  );
  return (
    <div className="two">
      <div>
        <Card title="Story">
          <div className="form">
            <Saved label="Creative concept" value={s.concept} rows={2} onSave={save("concept")} />
            <Saved label="Opening hook" value={s.hook} rows={2} onSave={save("hook")} />
            <Saved label="Narrative" value={s.narrative} rows={6} onSave={save("narrative")} />
            <Saved label="Ending" value={s.ending} rows={2} onSave={save("ending")} />
          </div>
        </Card>
        <Card title="Keep it consistent">
          <p className="small muted" style={{ marginTop: 0 }}>Added to every picture request, so people, places and look match from scene to scene.</p>
          <div className="form f2">{[["characters", "People"], ["locations", "Places"], ["period", "Period"], ["treatment", "Look"]].map(([k, l]) => <Saved key={k} label={l} value={s.continuity?.[k]} rows={3} max={600} onSave={(v) => patch({ story: { continuity: { ...s.continuity, [k]: v } } })} />)}</div>
        </Card>
      </div>
      <div>
        <Card title={slides ? "Slides" : "Scenes"}>
          <ol className="plain">{p.scenes.map((x: any) => <li key={x.id}>{x.chapter && x.chapter !== p.scenes[p.scenes.indexOf(x) - 1]?.chapter && <div className="small" style={{ color: "var(--accent)" }}>{x.chapter}</div>}<b>{x.title}</b> {!slides && <span className="muted small">{secs(x.start)} to {secs(x.end)}</span>}</li>)}</ol>
          <Link className="btn primary" style={{ display: "inline-block", marginTop: 12 }} href={`/projects/${p.id}/storyboard`}>{slides ? "Open the slides" : "Open the storyboard"}</Link>
        </Card>
        <Card title="Write it again">
          <label>What should change?<textarea value={feedback} maxLength={2000} placeholder="For example: a stronger opening" onChange={(e) => setFeedback(e.target.value)} /></label>
          <div style={{ marginTop: 10 }}><ActionButton disabled={busy} confirm="Replace all scenes with a new story? The current one is kept under Versions." onClick={async () => { await run("story", { feedback }); setFeedback(""); }}>Rewrite the story</ActionButton></div>
        </Card>
      </div>
    </div>
  );
}
