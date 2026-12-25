"use client";

import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api";
import { ActionButton, Card, Empty } from "@/components/ui";
import { post, Saved, secs, Select, useProject } from "@/components/studio";
import { Icon } from "@/components/icons";

export const shape = (p: any) => ({ "--shape": p.config.aspect.replace(":", "/") }) as any;

export function usePatchScene() {
  const { p, set, reload } = useProject();
  return async (id: number, json: any) => {
    const s = await api(`/api/studio/scenes/${id}`, { method: "PATCH", json });
    set({ ...p, scenes: p.scenes.map((x: any) => (x.id === id ? { ...x, ...s } : x)) });
    if ("duration" in json) reload();
  };
}

function Scene({ s, i, n }: { s: any; i: number; n: number }) {
  const { p, o, busy, set, run } = useProject();
  const patch = usePatchScene();
  const [wish, setWish] = useState("");
  const slides = p.format !== "reel";
  const save = (k: string) => (v: string) => patch(s.id, { [k]: k === "duration" ? Number(v) : v });
  const move = async (d: number) => { const ids = p.scenes.map((x: any) => x.id); [ids[i], ids[i + d]] = [ids[i + d], ids[i]]; set(await api(`/api/studio/projects/${p.id}/order`, { method: "PUT", json: { ids } })); };
  return (
    <Card title={`${i + 1}. ${s.title}`} actions={<>
      {s.chapter && <span className="small" style={{ color: "var(--accent)" }}>{s.chapter}</span>}
      {!slides && <span className="small muted">{secs(s.start)} to {secs(s.end)}</span>}
      <ActionButton kind="sm ghost" disabled={i === 0} onClick={() => move(-1)}>Move up</ActionButton><ActionButton kind="sm ghost" disabled={i === n - 1} onClick={() => move(1)}>Move down</ActionButton>
      <ActionButton kind="sm ghost" onClick={async () => set(await post(`projects/${p.id}/scenes?after=${s.id}`, { title: slides ? "New slide" : "New scene" }))}>Add after</ActionButton>
      <ActionButton kind="sm ghost" disabled={busy} confirm={`Delete "${s.title}"? It stays available under Versions.`} onClick={async () => set(await api(`/api/studio/scenes/${s.id}`, { method: "DELETE" }))}>Delete</ActionButton></>}>
      <div className="scene-card" style={shape(p)}>
        <div>
          <Link href={`/projects/${p.id}/media#s${s.id}`} className="tile"><div className="frame">{s.image ? <img src={s.image.url} alt={s.visual} loading="lazy" /> : <Icon name="image" />}</div><span className="small muted">{s.image ? "Change the picture" : "No picture yet"}</span></Link>
        </div>
        <div>
          {s.warnings.map((w: string) => <div className="alert warn small" key={w}>{w}. Check it, or add the fact under Research.</div>)}
          <div className="form">
            <div className="form f2"><Saved label="Title" value={s.title} max={160} onSave={save("title")} />{!slides && <Saved label="Seconds" type="number" value={s.duration} onSave={save("duration")} hint="Grows by itself if the voice is longer" />}</div>
            {slides && <Saved label="Headline on the slide" value={s.on_screen_text} max={200} onSave={save("on_screen_text")} />}
            <Saved label={slides ? "Supporting text on the slide" : "Narration"} value={s.narration} rows={3} max={2000} onSave={save("narration")} />
            <Saved label="What we see" value={s.visual} rows={2} max={2000} onSave={save("visual")} />
            {!slides && <div className="form f3"><Saved label="On-screen text" value={s.on_screen_text} max={200} onSave={save("on_screen_text")} />
              <Select label="Camera" value={s.camera} options={o.cameras} onChange={save("camera")} /><Select label="Transition in" value={s.transition} options={o.transitions} onChange={save("transition")} /></div>}
          </div>
          <details className="more"><summary>Prompts and direction</summary>
            <div className="form f2">
              <Saved label="Picture prompt" value={s.image_prompt} rows={4} max={3000} onSave={save("image_prompt")} />
              {!slides && <Saved label="Video prompt" value={s.video_prompt} rows={4} max={2000} onSave={save("video_prompt")} />}
              <Saved label="Lighting" value={s.lighting} max={600} onSave={save("lighting")} /><Saved label="Environment" value={s.environment} max={600} onSave={save("environment")} />
              <Saved label="People" value={s.characters} max={600} onSave={save("characters")} />{!slides && <Saved label="Sound direction" value={s.audio_direction} max={600} onSave={save("audio_direction")} hint="A note for you. Music is chosen in the editor." />}
              <Select label="Text position" value={s.text_position} options={["top", "middle", "bottom"]} onChange={save("text_position")} />
            </div>
          </details>
          <div className="row gap" style={{ marginTop: 8 }}>
            <input style={{ maxWidth: 340 }} aria-label={`Wish for ${s.title}`} placeholder="Optional: how to change it" value={wish} onChange={(e) => setWish(e.target.value)} />
            <ActionButton kind="sm" disabled={busy || !o.providers.text.ready} onClick={async () => { await run(`/scenes/${s.id}/rewrite`, { feedback: wish }); setWish(""); }}>Rewrite with AI</ActionButton>
          </div>
        </div>
      </div>
    </Card>
  );
}

export default function Storyboard() {
  const { p, set } = useProject();
  const slides = p.format !== "reel", n = p.scenes.length;
  const flagged = p.scenes.filter((s: any) => s.warnings.length).length;
  return (
    <>
      <div className="row gap" style={{ marginBottom: 16 }}>
        <span className="muted">{n} {slides ? "slides" : `scenes, ${secs(p.length)}`}{!slides && n > 0 && Math.abs(p.length - p.config.duration) > 0.6 && ` (you asked for ${p.config.duration} s)`}{flagged > 0 && `, ${flagged} with a number to check`}</span>
        {n > 0 && <Link className="btn primary right" href={`/projects/${p.id}/media`}>Continue to {slides ? "pictures" : "media"}</Link>}
      </div>
      {!n && <Empty>Nothing here yet.</Empty>}
      {p.scenes.map((s: any, i: number) => <Scene key={s.id} s={s} i={i} n={n} />)}
      <ActionButton onClick={async () => set(await post(`projects/${p.id}/scenes`, { title: slides ? "New slide" : "New scene" }))}>{slides ? "Add a slide" : "Add a scene"}</ActionButton>
    </>
  );
}
