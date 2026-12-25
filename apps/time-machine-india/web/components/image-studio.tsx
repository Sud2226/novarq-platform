"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, useApi } from "@/lib/api";
import { useJob } from "@/components/trends";
import { ActionButton, Badge, Card, Empty } from "@/components/ui";
import { Archive, blobUrl, post, Select, Upload, usd, useOptions } from "@/components/studio";

const EMPTY = { text: "", position: "bottom", size: "large", color: "", box: false };

function TextTool({ m, o, onSaved }: { m: any; o: any; onSaved: (m: any) => void }) {
  const [layers, setLayers] = useState<any[]>([{ ...EMPTY }]);
  const [x, setX] = useState<any>({ aspect: "", brand_id: "", logo_id: null, logo_position: "top_right", ai_label: false });
  const [url, setUrl] = useState("");
  const [logo, setLogo] = useState("");
  const body = { ...x, layers, aspect: x.aspect || null, brand_id: x.brand_id ? Number(x.brand_id) : null };
  const key = JSON.stringify(body);
  useEffect(() => { let live = true; const t = setTimeout(() => { blobUrl(`media/${m.id}/compose`, body).then((u) => live && setUrl(u)).catch(() => {}); }, 450); return () => { live = false; clearTimeout(t); }; }, [key, m.id]); // eslint-disable-line react-hooks/exhaustive-deps
  const edit = (i: number, v: any) => setLayers(layers.map((l, j) => (j === i ? { ...l, ...v } : l)));
  return (
    <Card title="Text and logo">
      <p className="small muted" style={{ marginTop: 0 }}>Set by the app on top of the picture, so spelling is exact in every language. The original picture is kept.</p>
      <div className="two"><div>{layers.map((l, i) => <div className="subcard form" key={i}>
        <label>Text {i + 1}<input value={l.text} maxLength={400} onChange={(e) => edit(i, { text: e.target.value })} /></label>
        <div className="form f3"><Select label="Position" value={l.position} options={["top", "middle", "bottom"]} onChange={(v) => edit(i, { position: v })} /><Select label="Size" value={l.size} options={["small", "medium", "large"]} onChange={(v) => edit(i, { size: v })} />
          <label>Colour<input type="color" value={l.color || "#ffffff"} onChange={(e) => edit(i, { color: e.target.value })} /></label></div>
        <label className="check"><input type="checkbox" checked={l.box} onChange={(e) => edit(i, { box: e.target.checked })} />Dark box behind the text</label></div>)}
        <button className="btn sm" style={{ marginTop: 8 }} onClick={() => setLayers([...layers, { ...EMPTY, size: "small" }])}>Add another line</button>
        <div className="form f2" style={{ marginTop: 12 }}>
          <Select label="Shape" value={x.aspect} options={{ "": "Same as the picture", ...o.aspects }} onChange={(v) => setX({ ...x, aspect: v })} />
          <Select label="Brand" value={x.brand_id} options={{ "": "None", ...Object.fromEntries(o.brands.map((b: any) => [b.id, b.name])) }} onChange={(v) => setX({ ...x, brand_id: v })} />
          <Select label="Logo position" value={x.logo_position} options={{ top_left: "Top left", top_right: "Top right", bottom_left: "Bottom left", bottom_right: "Bottom right" }} onChange={(v) => setX({ ...x, logo_position: v })} />
          <div className="col"><span className="small muted">{logo || "Or a one-off logo"}</span><Upload accept="image/*" fields={{ role: "logo" }} onDone={(f) => { setX({ ...x, logo_id: f.id }); setLogo(f.name); }}>Upload a logo</Upload></div>
        </div>
        <label className="check" style={{ marginTop: 8 }}><input type="checkbox" checked={x.ai_label} onChange={(e) => setX({ ...x, ai_label: e.target.checked })} />Add a small “AI-generated image” label</label>
        <div style={{ marginTop: 12 }}><ActionButton kind="primary" onClick={async () => onSaved(await post(`media/${m.id}/compose`, { ...body, save: true }))}>Save as a new picture</ActionButton></div>
      </div>{url && <img className="pic" src={url} alt="Preview with text" />}</div>
    </Card>
  );
}

export default function ImageStudio({ project }: { project?: any }) {
  const router = useRouter();
  const o = useOptions();
  const list = useApi(`/api/studio/media?kind=image&page_size=60&${project ? `project_id=${project.id}` : "loose=true"}`);
  const f = project?.brief?.fields;
  const [prompt, setPrompt] = useState<string>(f ? [f.concept, f.creative_direction].filter(Boolean).join(" ") : "");
  const [c, setC] = useState<any>({ aspect: project?.config.aspect ?? "4:5", style: project?.config.style ?? "cinematic", resolution: "1k", count: 1, lighting: "", palette: "", composition: "", custom_style: "" });
  const [refs, setRefs] = useState<any[]>([]);
  const [pick, setPick] = useState<number | null>(null);
  const [change, setChange] = useState("");
  const [archive, setArchive] = useState(false);
  const job = useJob(() => { setPick(null); list.reload(); }, "/api/studio/jobs/");
  useEffect(() => { const x = sessionStorage.getItem("tm_idea"); if (x && !project) { setPrompt(x); sessionStorage.removeItem("tm_idea"); } }, [project]);
  if (!o) return <div className="skeleton" />;
  const items = list.data?.items ?? [];
  const m = items.find((x: any) => x.id === pick) ?? items[0];
  const set = (k: string) => (v: any) => setC({ ...c, [k]: v });
  const any = (xs: string[]) => ({ "": "Let the AI choose", ...Object.fromEntries(xs.map((x) => [x, x])) });
  const make = async (json: any, count = 1) => {
    const e = await post(`images/estimate?count=${count}`);
    if (!window.confirm(`Make ${count} ${count === 1 ? "picture" : "pictures"} with ${e.engine}?\nEstimated cost: ${usd(e.usd)}.`)) return;
    job.start((await post("images", { ...c, count, references: refs.map((r) => r.id), project_id: project?.id ?? null, ...json })).job_id);
  };
  const shapeOf = (x: any) => Object.keys(o.aspects).reduce((a, b) => { const r = (s: string) => { const [w, h] = s.split(":").map(Number); return Math.abs(w / h - x.width / x.height); }; return r(b) < r(a) ? b : a; });
  const ready = o.providers.image.ready;
  return (
    <div className="two left">
      <div>
        <Card title="Describe the picture">
          <div className="form">
            <label>Picture<textarea rows={6} value={prompt} maxLength={3000} placeholder="For example: a professional image about fintech innovation" onChange={(e) => setPrompt(e.target.value)} /></label>
            <ActionButton kind="sm" disabled={prompt.trim().length < 3 || !o.providers.text.ready} onClick={async () => setPrompt((await post("images/improve", { prompt, project_id: project?.id ?? null })).prompt)}>Improve my description</ActionButton>
            <Select label="Style" value={c.style} options={o.styles} onChange={set("style")} />
            <div className="form f2"><Select label="Shape" value={c.aspect} options={o.aspects} onChange={set("aspect")} /><Select label="Resolution" value={c.resolution} options={o.resolutions} onChange={set("resolution")} /></div>
            <Select label="How many" value={String(c.count)} options={{ 1: "1 picture", 2: "2 variations", 3: "3 variations", 4: "4 variations" }} onChange={(v) => set("count")(Number(v))} />
            <details className="more"><summary>Light, colour and layout</summary><div className="form">
              <Select label="Lighting" value={c.lighting} options={any(o.lighting)} onChange={set("lighting")} /><Select label="Colours" value={c.palette} options={any(o.palettes)} onChange={set("palette")} /><Select label="Composition" value={c.composition} options={any(o.compositions)} onChange={set("composition")} />
              <label>Your own style words<input value={c.custom_style} maxLength={300} onChange={(e) => set("custom_style")(e.target.value)} /></label></div></details>
            <div><Upload accept="image/*" fields={{ role: "reference" }} onDone={(r) => setRefs((x) => [...x, r].slice(-5))}>Add a reference picture</Upload>
              {refs.length > 0 && <div className="gallery" style={{ gridTemplateColumns: "repeat(4, 1fr)", marginTop: 8 }}>{refs.map((r) => <button key={r.id} className="pick" onClick={() => setRefs(refs.filter((x) => x.id !== r.id))} aria-label={`Remove ${r.name}`}><img src={r.url} alt="" /></button>)}</div>}</div>
            <ActionButton kind="primary" disabled={!ready || job.busy || prompt.trim().length < 3} onClick={() => make({ prompt }, c.count)}>Generate</ActionButton>
            {!ready && <div className="alert warn small" style={{ margin: 0 }}>No picture provider is connected on the server.</div>}
          </div>
        </Card>
      </div>
      <div>
        {job.job && job.job.status !== "done" && <div className={`alert ${job.job.status === "failed" ? "bad" : "info"}`} role="status">{job.job.status === "failed" ? job.job.error : <><span className="spinner" /> {job.job.message || "Waiting for its turn"}…</>}</div>}
        {!m ? <Card><Empty>Your pictures will appear here. No script or storyboard is needed.</Empty><div className="row gap" style={{ marginTop: 12 }}><button className="btn" onClick={() => setArchive(true)}>Find a real archive photo</button></div></Card> : <>
          <Card>
            <div className="frame contain" style={{ aspectRatio: "auto", maxHeight: "68vh" }}><img src={m.url} alt={m.prompt || m.name} style={{ maxHeight: "68vh" }} /></div>
            <p className="small muted">{m.width} × {m.height} <Badge value={{ generated: "AI-generated", uploaded: "your file", archive: "archive photo", composed: "with text" }[m.origin as string] ?? m.origin} />{m.prompt && <><br />{m.prompt}</>}</p>
            <div className="scene-tools">
              <a className="btn primary sm" href={m.download_url}>Download</a>
              <ActionButton kind="sm" disabled={!ready || job.busy} onClick={() => make({ prompt: m.prompt || prompt, ...(m.meta.options ?? {}), edit_of: null })}>Make again</ActionButton>
              <ActionButton kind="sm" disabled={!ready || job.busy} onClick={() => make({ prompt: "Create a fresh variation of this picture with a different framing", edit_of: m.id, aspect: shapeOf(m) }, 2)}>2 variations</ActionButton>
              <ActionButton kind="sm" disabled={Math.max(m.width, m.height) * 2 > 8192} onClick={async () => { const n = await post(`media/${m.id}/enlarge`); await list.reload(); setPick(n.id); }}>Enlarge 2x</ActionButton>
              {!project && <ActionButton kind="sm" onClick={async () => { const name = window.prompt("Save into a new project named", m.prompt.slice(0, 60) || "Pictures"); if (name) router.push(`/projects/${(await post(`media/${m.id}/save-to-project`, { new_project: name })).project_id}/image`); }}>Save to a project</ActionButton>}
              <button className="btn sm ghost" onClick={() => setArchive(true)}>Archive photos</button>
              <ActionButton kind="sm ghost" confirm="Delete this picture?" onClick={async () => { await api(`/api/studio/media/${m.id}`, { method: "DELETE" }); setPick(null); list.reload(); }}>Delete</ActionButton>
            </div>
            <p className="small muted">Enlarging makes the file bigger and sharper-edged. It doesn’t add new detail.</p>
            <div className="row gap"><input className="grow" style={{ width: "auto" }} aria-label="Change this picture" placeholder="Change this picture: for example, make it night" value={change} onChange={(e) => setChange(e.target.value)} />
              <ActionButton kind="sm" disabled={!ready || job.busy || change.trim().length < 3} onClick={async () => { await make({ prompt: change, edit_of: m.id, aspect: shapeOf(m) }); setChange(""); }}>Edit with AI</ActionButton></div>
          </Card>
          <TextTool key={m.id} m={m} o={o} onSaved={async (n) => { await list.reload(); setPick(n.id); }} />
          <Card title="All pictures"><div className="gallery">{items.map((x: any) => <button key={x.id} className="pick" aria-pressed={x.id === m.id} onClick={() => { setPick(x.id); window.scrollTo({ top: 0, behavior: "smooth" }); }}><img src={x.url} alt={x.prompt || x.name} loading="lazy" /></button>)}</div></Card>
        </>}
      </div>
      {archive && <Archive query={prompt.split(" ").slice(0, 4).join(" ")} projectId={project?.id} onDone={() => { setPick(null); list.reload(); }} onClose={() => setArchive(false)} />}
    </div>
  );
}
