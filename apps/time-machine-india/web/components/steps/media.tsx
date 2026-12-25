"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useApi } from "@/lib/api";
import { ActionButton, Badge, Card, Empty } from "@/components/ui";
import { Archive, blobUrl, Dialog, PaidButton, Select, Upload, useProject } from "@/components/studio";
import { Icon } from "@/components/icons";
import { shape, usePatchScene } from "@/components/steps/storyboard";

const ORIGIN: Record<string, string> = { generated: "AI-generated", uploaded: "Your file", archive: "Archive photo", composed: "Edited" };

function Earlier({ s, onClose }: { s: any; onClose: () => void }) {
  const patch = usePatchScene();
  const { data } = useApi(`/api/studio/media?scene_id=${s.id}&page_size=60`);
  const rows = data?.items.filter((m: any) => ["image", "video"].includes(m.kind) && m.origin !== "composed") ?? [];
  return (
    <Dialog title={`Earlier pictures and clips: ${s.title}`} onClose={onClose}>
      {data && !rows.length && <Empty>Nothing yet.</Empty>}
      <div className="gallery">{rows.map((m: any) => (
        <div key={m.id} className="col">{m.kind === "video" ? <video className="pic" src={m.url} controls muted preload="metadata" /> : <img className="pic" src={m.url} alt="" />}
          {[s.image?.id, s.clip?.id].includes(m.id) ? <Badge value="in use" tone="good" /> : <ActionButton kind="sm" onClick={async () => { await patch(s.id, m.kind === "video" ? { clip_id: m.id } : { image_id: m.id }); onClose(); }}>Use this one</ActionButton>}</div>))}</div>
    </Dialog>
  );
}

function SceneMedia({ s, i }: { s: any; i: number }) {
  const { p, o, reload } = useProject();
  const patch = usePatchScene();
  const [open, setOpen] = useState("");
  const video = p.format === "reel";
  const up = { project_id: p.id, scene_id: s.id };
  return (
    <Card title={<span id={`s${s.id}`}>{i + 1}. {s.title}</span>} actions={video && <Badge value={s.motion} tone={s.clip ? "good" : s.image ? "info" : "muted"} />}>
      <div className="scene-card" style={shape(p)}>
        <div>
          <div className="frame">{s.clip ? <video src={s.clip.url} controls muted loop playsInline preload="metadata" /> : s.image ? <img src={s.image.url} alt={s.visual} /> : <Icon name="image" />}</div>
          {(s.clip ?? s.image) && <span className="small muted">{ORIGIN[(s.clip ?? s.image).origin]}{s.image?.origin === "archive" && !s.clip && <>: <a href={s.image.meta.page} target="_blank" rel="noreferrer">{s.image.meta.author}, {s.image.meta.license}</a></>}</span>}
        </div>
        <div className="col">
          <p style={{ margin: 0 }}>{s.visual}</p>
          {s.error && <div className="alert bad small" style={{ margin: 0 }}>{s.error}</div>}
          <div><b className="small">Picture</b>
            <div className="scene-tools" style={{ marginTop: 6 }}>
              <PaidButton what="images" sceneIds={[s.id]} kind="sm" disabled={!o.providers.image.ready}>{s.image ? "Make again" : "Generate"}</PaidButton>
              <Upload accept="image/*" fields={{ role: "scene_image", ...up }} onDone={reload}>Upload</Upload>
              <button className="btn sm" onClick={() => setOpen("archive")}>Archive photos</button>
              <button className="btn sm ghost" onClick={() => setOpen("earlier")}>Earlier ones</button>
              {s.image && <a className="btn sm ghost" href={s.image.download_url}>Download</a>}
            </div></div>
          {video && <div><b className="small">Movement</b>
            <div className="scene-tools" style={{ marginTop: 6 }}>
              <PaidButton what="clips" sceneIds={[s.id]} kind="sm" disabled={!o.providers.video.ready || !s.image}>{s.clip ? "Make the clip again" : "Turn into an AI video clip"}</PaidButton>
              <Upload accept="video/mp4,video/quicktime,video/webm" fields={{ role: "scene_clip", ...up }} onDone={reload}>Upload a clip</Upload>
              {s.clip && <ActionButton kind="sm ghost" onClick={() => patch(s.id, { remove: ["clip"] })}>Use a camera move instead</ActionButton>}
            </div></div>}
          {video && <div><b className="small">Voice</b> {s.voice_is_old && <Badge value="words changed since" tone="warn" />}
            {s.narration ? <p className="small muted" style={{ margin: "4px 0" }}>“{s.narration}”</p> : <p className="small muted" style={{ margin: "4px 0" }}>No narration in this scene.</p>}
            {s.voice && <audio controls src={s.voice.url} preload="none" style={{ height: 34, maxWidth: "100%" }} />}
            <div className="scene-tools" style={{ marginTop: 6 }}>
              <PaidButton what="voices" sceneIds={[s.id]} kind="sm" disabled={!o.providers.voice.ready || !s.narration}>{s.voice ? "Record again" : "Generate voice"}</PaidButton>
              <Upload accept="audio/*" fields={{ role: "scene_voice", ...up }} onDone={reload}>Upload a recording</Upload>
              {s.voice && <ActionButton kind="sm ghost" onClick={() => patch(s.id, { remove: ["voice"] })}>Remove</ActionButton>}
            </div></div>}
        </div>
      </div>
      {open === "archive" && <Archive query={s.archive_query || s.title} sceneId={s.id} onDone={reload} onClose={() => setOpen("")} />}
      {open === "earlier" && <Earlier s={s} onClose={() => setOpen("")} />}
    </Card>
  );
}

function Voice() {
  const { p, o, patch, reload } = useProject();
  const a = p.audio;
  const { data } = useApi("/api/studio/voices");
  const [gender, setGender] = useState("");
  const [say, setSay] = useState({ word: "", say: "" });
  const [clip, setClip] = useState("");
  const save = (x: any) => patch({ audio: x });
  const list = (data?.items ?? []).filter((v: any) => !gender || v.gender === gender);
  const current = data?.items.find((v: any) => v.id === (a.voice || data.default));
  return (
    <Card title="Voice">
      {!o.providers.voice.ready && <div className="alert warn small">No voice provider is connected. You can upload your own narration.</div>}
      {data?.problem && <div className="alert warn small">{data.problem}</div>}
      <div className="form">
        <Select label="Voice type" value={gender} options={{ "": "All voices", female: "Female", male: "Male" }} onChange={setGender} />
        <label>Voice<select value={a.voice} onChange={(e) => save({ voice: e.target.value, voice_name: data?.items.find((v: any) => v.id === e.target.value)?.name ?? "" })}>
          <option value="">{current && !a.voice ? `Default: ${current.name}` : "Default"}</option>{a.voice && !list.some((v: any) => v.id === a.voice) && <option value={a.voice}>{a.voice_name || a.voice}</option>}
          {list.map((v: any) => <option key={v.id} value={v.id}>{v.name}{v.accent && `, ${v.accent}`}</option>)}</select></label>
        <Select label="Emotion" value={a.emotion} options={o.emotions} onChange={(v) => save({ emotion: v })} />
        <label>Speed: {a.speed}x<input type="range" min={0.7} max={1.2} step={0.05} defaultValue={a.speed} onMouseUp={(e) => save({ speed: Number(e.currentTarget.value) })} onTouchEnd={(e) => save({ speed: Number(e.currentTarget.value) })} onKeyUp={(e) => save({ speed: Number(e.currentTarget.value) })} /></label>
        <Select label="Language" value={p.config.language} options={o.languages} onChange={(v) => patch({ config: { language: v } })} />
        <ActionButton kind="sm" disabled={!o.providers.voice.ready} onClick={async () => setClip(await blobUrl("voices/preview", { text: (p.scenes.find((s: any) => s.narration)?.narration ?? "Hello").slice(0, 200), language: p.config.language, voice: a.voice, speed: a.speed, emotion: a.emotion, pronunciation: a.pronunciation }))}>Listen to a sample</ActionButton>
        {clip && <audio controls autoPlay src={clip} style={{ width: "100%", height: 36 }} />}
      </div>
      <details className="more"><summary>Pronunciation{a.pronunciation.length > 0 && ` (${a.pronunciation.length})`}</summary>
        <p className="small muted" style={{ margin: "0 0 8px" }}>Write a word the way it should sound. Subtitles keep the real spelling.</p>
        {a.pronunciation.map((r: any, i: number) => <div className="row gap small" key={r.word}><span className="grow">{r.word} → {r.say}</span><button className="btn sm ghost" onClick={() => save({ pronunciation: a.pronunciation.filter((_: any, j: number) => j !== i) })}>Remove</button></div>)}
        <div className="form"><label>Word<input value={say.word} onChange={(e) => setSay({ ...say, word: e.target.value })} /></label><label>Say it like<input value={say.say} onChange={(e) => setSay({ ...say, say: e.target.value })} /></label>
          <ActionButton kind="sm" disabled={!say.word.trim() || !say.say.trim()} onClick={async () => { await save({ pronunciation: [...a.pronunciation, say] }); setSay({ word: "", say: "" }); }}>Add</ActionButton></div>
      </details>
      <div style={{ marginTop: 10 }}><b className="small">Your own full narration</b>
        {p.own_narration ? <><audio controls src={p.own_narration.url} style={{ width: "100%", height: 34 }} /><ActionButton kind="sm ghost" onClick={() => save({ narration_id: null })}>Use scene voices instead</ActionButton></>
          : <div style={{ marginTop: 6 }}><Upload accept="audio/*" fields={{ role: "narration", project_id: p.id }} onDone={reload}>Upload one recording</Upload><p className="small muted">Plays over the whole video in place of the scene voices.</p></div>}
      </div>
    </Card>
  );
}

export default function Media() {
  const { p, o } = useProject();
  const video = p.format === "reel";
  useEffect(() => { document.getElementById(window.location.hash.slice(1))?.scrollIntoView(); }, []);
  const count = (f: (s: any) => any) => p.scenes.filter(f).length, n = p.scenes.length;
  const spoken = count((s) => s.narration);
  return (
    <div className="two">
      <div>{p.scenes.map((s: any, i: number) => <SceneMedia key={s.id} s={s} i={i} />)}</div>
      <div>
        <Card title="Make what's missing">
          <div className="col">
            <div className="small muted">{count((s) => s.image || s.clip)} of {n} pictures{video && <>, {count((s) => s.clip)} AI or uploaded clips, {count((s) => s.voice)} of {spoken} voices</>}</div>
            <PaidButton what="images" kind="primary" disabled={!o.providers.image.ready}>Generate missing pictures</PaidButton>
            {video && <PaidButton what="voices" disabled={!o.providers.voice.ready}>Generate missing voices</PaidButton>}
            {video && <PaidButton what="clips" disabled={!o.providers.video.ready}>Turn pictures into AI clips</PaidButton>}
          </div>
          {!o.providers.image.ready && <div className="alert warn small" style={{ marginTop: 10 }}>No picture provider is connected. Upload pictures or use archive photos.</div>}
          <p className="small muted">You see the estimated cost before anything starts. {video && "Scenes without a clip use a camera move on the picture, and are labelled that way."}</p>
          <Link className="btn" style={{ display: "inline-block" }} href={`/projects/${p.id}/${video ? "editor" : "preview"}`}>Continue to {video ? "the editor" : "preview"}</Link>
        </Card>
        {video && <Voice />}
      </div>
    </div>
  );
}
