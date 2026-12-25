"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { ActionButton, Badge, Card } from "@/components/ui";
import { JobLine, useJob } from "@/components/trends";

const LANG: Record<string, string> = { en: "English", hi: "Hindi", mr: "Marathi" };
const pretty = (k: string) => k.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());

/** Edits any draft: text fields, lists of words and lists of scenes. */
function Field({ name, value, onChange }: { name: string; value: any; onChange: (v: any) => void }) {
  if (typeof value === "number") return <label>{pretty(name)}<input type="number" value={value} onChange={(e) => onChange(Number(e.target.value))} /></label>;
  if (typeof value === "string") return <label>{pretty(name)}{value.length > 70 || ["caption", "text", "script", "description", "voiceover", "visual"].includes(name)
    ? <textarea value={value} rows={Math.min(12, Math.ceil(value.length / 80) + 1)} onChange={(e) => onChange(e.target.value)} /> : <input value={value} onChange={(e) => onChange(e.target.value)} />}</label>;
  if (Array.isArray(value) && value.every((v) => typeof v === "string")) {
    const sep = name === "claims" ? "\n" : ["hashtags"].includes(name) ? " " : ", ";
    return <label>{pretty(name)}<textarea defaultValue={value.join(sep)} onBlur={(e) => onChange(e.target.value.split(name === "claims" ? "\n" : name === "hashtags" ? /\s+/ : ",").map((s) => s.trim()).filter(Boolean))} /></label>;
  }
  if (Array.isArray(value)) return (
    <fieldset><legend>{pretty(name)}</legend>
      {value.map((row, i) => <div className="subcard" key={i}><b className="small">{i + 1}</b><div className="form f2">{Object.entries(row).map(([k, v]) => <Field key={k} name={k} value={v} onChange={(nv) => onChange(value.map((r, j) => (j === i ? { ...r, [k]: nv } : r)))} />)}</div></div>)}
    </fieldset>
  );
  return null;
}

export default function Draft({ item, onChange, onReel }: { item: any; onChange: () => void; onReel?: () => void }) {
  const [body, setBody] = useState(item.body);
  const [checked, setChecked] = useState(false);
  const dirty = JSON.stringify(body) !== JSON.stringify(item.body);
  const job = useJob(onChange);
  const patch = async (json: any) => { await api(`/api/trends/content/${item.id}`, { method: "PATCH", json }); onChange(); };
  const text = Object.entries(body).filter(([k]) => k !== "claims").map(([k, v]) => `${pretty(k)}\n${Array.isArray(v) ? v.map((x: any) => (typeof x === "string" ? x : Object.values(x).join("\n"))).join("\n") : v}`).join("\n\n");
  return (
    <Card title={item.format_label} actions={<><Badge value={LANG[item.language]} tone="info" /><Badge value={item.status} /></>}>
      {item.warnings.length > 0 && <div className="alert warn"><b>Check before you use this</b><ul>{item.warnings.map((w: string) => <li key={w}>{w}</li>)}</ul></div>}
      <div className="form">{Object.entries(body).map(([k, v]) => <Field key={k} name={k} value={v} onChange={(nv) => setBody({ ...body, [k]: nv })} />)}</div>
      {item.pictures.length > 0 && <div className="reels-grid" style={{ marginTop: 14 }}>{item.pictures.map((p: string, i: number) => <a key={p} href={p} download target="_blank" rel="noreferrer"><img className="pic" src={p} alt={`Picture ${i + 1}`} />Download {i + 1}</a>)}</div>}
      <JobLine job={job.job} />
      {item.warnings.length > 0 && item.status === "draft" && <label className="check" style={{ marginTop: 12 }}><input type="checkbox" checked={checked} onChange={(e) => setChecked(e.target.checked)} />I checked these claims</label>}
      <div className="row gap" style={{ marginTop: 14 }}>
        {dirty && <ActionButton kind="primary" onClick={() => patch({ body })}>Save changes</ActionButton>}
        {!dirty && item.status === "draft" && <ActionButton kind="good" disabled={item.warnings.length > 0 && !checked} onClick={() => patch({ status: "approved", checked })}>Approve</ActionButton>}
        {item.can_make_pictures && !dirty && <ActionButton disabled={job.busy} confirm={item.pictures.length ? "Make the pictures again? This may cost money again." : undefined} onClick={async () => job.start((await api(`/api/trends/content/${item.id}/pictures`, { method: "POST" })).job_id)}>{item.pictures.length ? "Make pictures again" : "Make pictures"}</ActionButton>}
        {item.format === "reel" && onReel && <button className="btn" onClick={onReel}>Make this reel</button>}
        <ActionButton onClick={() => navigator.clipboard.writeText(text)}>Copy text</ActionButton>
        <ActionButton kind="ghost" confirm="Remove this draft from the list?" onClick={() => patch({ status: "archived" })}>Remove</ActionButton>
      </div>
      <p className="small muted">Written by {item.engine}{item.approved_by && ` · approved by ${item.approved_by}`}</p>
    </Card>
  );
}
