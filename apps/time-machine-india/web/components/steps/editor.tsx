"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useApi } from "@/lib/api";
import { ActionButton, Card } from "@/components/ui";
import { Saved, secs, Select, useProject } from "@/components/studio";
import { usePatchScene } from "@/components/steps/storyboard";

function Volume({ label, value, onSave }: { label: string; value: number; onSave: (v: number) => any }) {
  const [v, setV] = useState(value);
  useEffect(() => setV(value), [value]);
  const save = () => v !== value && onSave(v);
  return <label>{label}: {Math.round(v * 100)}%<input type="range" min={0} max={1.5} step={0.05} value={v} onChange={(e) => setV(Number(e.target.value))} onMouseUp={save} onTouchEnd={save} onKeyUp={save} /></label>;
}

export default function Editor() {
  const { p, o, busy, patch, run } = useProject();
  const router = useRouter();
  const patchScene = usePatchScene();
  const music = useApi<any[]>("/api/assets?kind=music").data ?? [];
  const [pick, setPick] = useState(0);
  const started = useRef(false);
  useEffect(() => { if (started.current && !busy && p.job?.status === "done") router.push(`/projects/${p.id}/preview`); }, [busy, p, router]);
  const s = p.scenes[Math.min(pick, p.scenes.length - 1)];
  if (!s) return null;
  const a = p.audio, save = (x: any) => patch({ audio: x });
  const lacking = p.scenes.filter((x: any) => !x.image && !x.clip).length, old = p.scenes.filter((x: any) => x.voice_is_old).length;
  const flex = (x: any) => ({ flex: `${x.end - x.start} 1 0` });
  const lane = (cls: string, text: (x: any) => string, on: (x: any) => any) => <div className="lane">{p.scenes.map((x: any, i: number) => <button key={x.id} className={`block ${on(x) ? cls : "none"}`} style={flex(x)} aria-pressed={i === pick} onClick={() => setPick(i)} title={text(x)}>{text(x)}</button>)}</div>;
  return (
    <>
      <Card title={`Timeline, ${secs(p.length)}`}>
        <div className="timeline">
          <div className="track"><span>Pictures</span><div className="lane pics">{p.scenes.map((x: any, i: number) => <button key={x.id} className="block" style={{ ...flex(x), ...(x.image ? { backgroundImage: `url("${x.image.url}")` } : {}) }} aria-pressed={i === pick} onClick={() => setPick(i)} title={x.title}>{i + 1}{x.clip && " ▶"}</button>)}</div></div>
          <div className="track"><span>Text</span>{lane("txt", (x) => x.on_screen_text || "No text", (x) => x.on_screen_text)}</div>
          <div className="track"><span>Voice</span>{p.own_narration ? <div className="block voice">Your recording</div> : lane("voice", (x) => (x.voice ? x.narration : x.narration ? "Not recorded" : "Silent"), (x) => x.voice)}</div>
          <div className="track"><span>Music</span><div className="block song">{p.music?.label ?? (a.music === "none" ? "No music" : `${a.music} (original, made by the app)`)}</div></div>
        </div>
      </Card>
      <div className="two">
        <Card title={`Scene ${Math.min(pick, p.scenes.length - 1) + 1}: ${s.title}`} actions={<Link className="btn sm" href={`/projects/${p.id}/media#s${s.id}`}>Replace the picture or clip</Link>}>
          <div className="scene-card" style={{ "--shape": p.config.aspect.replace(":", "/") } as any}>
            <div className="frame contain">{s.clip ? <video key={s.clip.id} src={s.clip.url} controls playsInline muted preload="metadata" /> : s.image ? <img src={s.image.url} alt={s.visual} /> : <span className="small">No picture</span>}</div>
            <div className="form">
              {s.voice && <audio key={s.voice.id} controls src={s.voice.url} preload="none" style={{ height: 34, width: "100%" }} />}
              <div className="form f2">
                <Saved key={`d${s.id}`} label="Seconds" type="number" value={s.duration} onSave={(v) => patchScene(s.id, { duration: Number(v) })} hint={s.end - s.start > s.duration + 0.05 ? `Plays ${secs(s.end - s.start)} so the voice fits` : undefined} />
                <Select label="Transition in" value={s.transition} options={o.transitions} onChange={(v) => patchScene(s.id, { transition: v })} />
                <Select label={s.clip ? "Camera (not used with a clip)" : "Camera move"} value={s.camera} options={o.cameras} onChange={(v) => patchScene(s.id, { camera: v })} />
                <Select label="Text position" value={s.text_position} options={["top", "middle", "bottom"]} onChange={(v) => patchScene(s.id, { text_position: v })} />
              </div>
              <Saved key={`t${s.id}`} label="Text on screen" value={s.on_screen_text} max={200} onSave={(v) => patchScene(s.id, { on_screen_text: v })} />
              <Saved key={`n${s.id}`} label="Narration and subtitles" rows={3} value={s.narration} max={2000} onSave={(v) => patchScene(s.id, { narration: v })} hint={s.voice_is_old ? "The words changed. Record this scene's voice again under Media." : undefined} />
            </div>
          </div>
        </Card>
        <div>
          <Card title="Sound and finish">
            <div className="form">
              <label>Music<select value={p.music ? `t${p.music.id}` : a.music} onChange={(e) => save(e.target.value.startsWith("t") && music.some((m) => `t${m.id}` === e.target.value) ? { music_id: Number(e.target.value.slice(1)) } : { music: e.target.value, music_id: null })}>
                <optgroup label="Original music made by the app">{o.moods.map((m: string) => <option key={m} value={m}>{m[0].toUpperCase() + m.slice(1)}</option>)}</optgroup>
                {music.length > 0 && <optgroup label="Your licensed tracks">{music.map((m) => <option key={m.id} value={`t${m.id}`}>{m.label}</option>)}</optgroup>}
                <option value="none">No music</option></select></label>
              <Volume label="Music volume" value={a.music_volume} onSave={(v) => save({ music_volume: v })} />
              <Volume label="Voice volume" value={a.voice_volume} onSave={(v) => save({ voice_volume: v })} />
              <label className="check"><input type="checkbox" checked={a.subtitles} onChange={(e) => save({ subtitles: e.target.checked })} />Subtitles</label>
              <label className="check"><input type="checkbox" checked={p.config.ai_label} onChange={(e) => patch({ config: { ai_label: e.target.checked } })} />Small “AI-generated visual” label</label>
              <label>Brand logo and colours<select value={p.brand_id ?? ""} onChange={(e) => patch(e.target.value ? { brand_id: Number(e.target.value) } : { clear_brand: true })}><option value="">None</option>{o.brands.map((b: any) => <option key={b.id} value={b.id}>{b.name}</option>)}</select></label>
              <Select label="Shape" value={p.config.aspect} options={o.aspects} onChange={(v) => patch({ config: { aspect: v } })} />
            </div>
            <p className="small muted">Add your own licensed tracks in <Link href="/settings">Settings</Link>.</p>
          </Card>
          <Card title="Make the video">
            {lacking > 0 && <div className="alert warn small">{lacking} {lacking === 1 ? "scene has" : "scenes have"} no picture yet.</div>}
            {old > 0 && <div className="alert warn small">{old} {old === 1 ? "voice is" : "voices are"} older than the words.</div>}
            <ActionButton kind="primary" disabled={busy || lacking > 0} onClick={async () => { started.current = true; await run("render"); }}>{p.render ? "Make the video again" : "Make the video"}</ActionButton>
            <p className="small muted">Free: it runs on your own server. A 60-second video takes a few minutes.</p>
          </Card>
        </div>
      </div>
    </>
  );
}
