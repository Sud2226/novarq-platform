"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { ActionButton, Card } from "@/components/ui";
import { FORMATS, post, Saved, useProject } from "@/components/studio";

const FIELDS: [string, string, number][] = [
  ["topic", "Topic", 0], ["objective", "Objective", 2], ["audience", "Target audience", 2], ["concept", "Content concept", 4], ["creative_direction", "Creative direction", 3], ["structure", "Recommended structure", 5],
  ["language", "Language", 0], ["visual_style", "Visual style", 0], ["duration", "Duration", 0], ["output", "Output", 0], ["research", "Research needed", 2], ["engagement", "Engagement strategy", 2],
];

export default function Brief() {
  const { p, busy, patch, run, set } = useProject();
  const router = useRouter();
  const [answers, setAnswers] = useState("");
  const [feedback, setFeedback] = useState("");
  const f = p.brief.fields;
  if (!f) return busy ? <div className="skeleton" style={{ height: 320 }} /> : (
    <Card title="The brief isn't written yet"><p>{p.idea}</p><ActionButton kind="primary" onClick={() => run("brief")}>Write the brief</ActionButton></Card>
  );
  const approved = p.brief_status === "approved";
  const next = { image: "image", package: p.brief.needs_research ? "research" : "package" }[p.format as string] ?? (p.brief.needs_research && !["approved", "skipped"].includes(p.research_status) ? "research" : "story");
  return (
    <div className="two">
      <div>
        {p.brief.questions?.length > 0 && !approved && <Card title="A few answers would make this better">
          <ol className="plain">{p.brief.questions.map((q: string) => <li key={q}>{q}</li>)}</ol>
          <label>Your answers<textarea value={answers} maxLength={2000} onChange={(e) => setAnswers(e.target.value)} /></label>
          <div style={{ marginTop: 10 }}><ActionButton kind="primary" disabled={busy || !answers.trim()} onClick={() => run("brief", { answers })}>Update the brief</ActionButton></div>
        </Card>}
        <Card title="Creative brief">
          <div className="form f2">{FIELDS.map(([k, l, rows]) => <Saved key={k} label={l} value={f[k]} rows={rows || undefined} max={2000} onSave={(v) => patch({ brief_fields: { [k]: v } })} />)}</div>
        </Card>
      </div>
      <div>
        <Card title={approved ? "Approved" : "Your decision"}>
          <p className="small muted" style={{ marginTop: 0 }}>{approved ? "Later steps use this brief. Changes here apply to whatever you write next." : "Nothing is generated or paid for beyond this text until you approve. You can edit any field."}</p>
          {approved ? <button className="btn primary" onClick={() => router.push(`/projects/${p.id}/${next}`)}>Continue</button>
            : <ActionButton kind="primary" disabled={busy} onClick={async () => { set(await post(`projects/${p.id}/brief/approve`)); router.push(`/projects/${p.id}/${next}`); }}>Approve and continue</ActionButton>}
        </Card>
        {!p.scenes.length && <Card title="Change direction">
          <label>What should be different?<textarea value={feedback} maxLength={2000} placeholder="For example: more humour, for students" onChange={(e) => setFeedback(e.target.value)} /></label>
          <div style={{ marginTop: 10 }}><ActionButton disabled={busy} onClick={async () => { await run("brief", { feedback }); setFeedback(""); }}>{feedback.trim() ? "Rewrite with this" : "Write another version"}</ActionButton></div>
          <label style={{ marginTop: 14 }}>Format<select value={p.format} disabled={busy} onChange={(e) => { if (window.confirm("Rewrite the brief for this format?")) run("brief", { format: e.target.value }).catch((x) => window.alert(x.message)); }}>{FORMATS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>
        </Card>}
        <Card title="Your request"><p style={{ margin: 0 }}>{p.idea}</p>{p.references.length > 0 && <p className="small muted">Files: {p.references.map((r: any) => r.name).join(", ")}</p>}</Card>
      </div>
    </div>
  );
}
