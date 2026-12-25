"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { API, api, getToken, useApi } from "@/lib/api";
import { ActionButton, Badge, Card, Empty } from "@/components/ui";
import { post, secs, useProject } from "@/components/studio";

const CHECKS: Record<string, string> = { size: "Exact size", frame_rate: "Steady 30 frames per second", h264: "H.264 video", sound: "AAC sound", length: "Full length", no_black_frames: "No black gaps" };

function Slides({ ids }: { ids: number[] }) {
  const { p } = useProject();
  const { data } = useApi(`/api/studio/media?project_id=${p.id}&kind=image&page_size=100`);
  return <div className="gallery" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(210px, 1fr))" }}>{ids.map((id) => data?.items.find((m: any) => m.id === id)).filter(Boolean).map((m: any) => <a key={m.id} href={m.download_url}><img className="pic" src={m.url} alt={m.name} /><span className="small">Download {m.name.toLowerCase()}</span></a>)}</div>;
}

export default function Preview() {
  const { p, busy, run, reload, set } = useProject();
  const router = useRouter();
  const video = p.format === "reel", m = p.render;
  const [caption, setCaption] = useState<string>(p.story.caption ?? "");
  const [tags, setTags] = useState<string>((p.story.hashtags ?? []).join(" "));
  useEffect(() => { setCaption(p.story.caption ?? ""); setTags((p.story.hashtags ?? []).join(" ")); }, [p.story.caption, p.story.hashtags]);
  const hashtags = tags.split(/\s+/).filter(Boolean).map((t) => (t.startsWith("#") ? t : `#${t}`));
  const lacking = p.scenes.filter((s: any) => !s.image && !s.clip).length;
  const subtitles = async () => {
    const t = getToken();
    const r = await fetch(`${API}/api/studio/projects/${p.id}/subtitles`, { headers: t ? { Authorization: `Bearer ${t}` } : {} });
    if (!r.ok) throw new Error("This video has no subtitles");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(await r.blob()); a.download = `${p.title}.srt`; a.click();
  };
  const make = <ActionButton kind={m ? "" : "primary"} disabled={busy || lacking > 0} onClick={() => run("render")}>{m ? "Make it again" : video ? "Make the video" : "Finish the slides"}</ActionButton>;
  if (!m) return <Card title={video ? "No video yet" : "Slides aren't finished yet"}>{lacking > 0 && <p>{lacking} {video ? "scenes" : "slides"} still need a picture. <Link href={`/projects/${p.id}/media`}>Add them</Link></p>}{make}</Card>;
  const other = p.config.aspect === "9:16" ? ["16:9", "horizontal"] : ["9:16", "vertical"];
  return (
    <div className="two">
      <div>
        {video ? <video className="big-video" key={m.id} src={m.url} poster={p.cover} controls playsInline /> : <Card title={`${m.meta.slides.length} slides`}><Slides ids={m.meta.slides} /></Card>}
        {video && <p className="small muted">{m.width} × {m.height}, {secs(m.duration)}, {(m.size / 1e6).toFixed(1)} MB. {m.meta.clips > 0 && `${m.meta.clips} video ${m.meta.clips === 1 ? "clip" : "clips"}. `}{m.meta.stills > 0 && `${m.meta.stills} ${m.meta.stills === 1 ? "scene uses" : "scenes use"} a camera move on a still picture.`}</p>}
      </div>
      <div>
        <Card title="Download">
          <div className="scene-tools">
            <a className="btn primary" href={m.download_url}>{video ? "Video (MP4)" : "All slides (ZIP)"}</a>
            {video && <a className="btn" href={`${p.cover}&download=1`}>Cover</a>}
            {video && <ActionButton onClick={subtitles}>Subtitles (SRT)</ActionButton>}
          </div>
          <div className="scene-tools" style={{ marginTop: 10 }}>{make}
            {video && <ActionButton onClick={async () => { const n = await post(`projects/${p.id}/duplicate`); await api(`/api/studio/projects/${n.id}`, { method: "PATCH", json: { config: { aspect: other[0] }, title: `${p.title} (${other[1]})` } }); router.push(`/projects/${n.id}/editor`); }}>Copy as {other[1]}</ActionButton>}</div>
          {video && <details className="more"><summary>File checks</summary>{Object.entries(m.meta.checks).map(([k, ok]) => <div key={k} className="small">{ok ? "✓" : "✗"} {CHECKS[k] ?? k}</div>)}{!m.meta.checks.no_black_frames && <p className="small muted">A dark stretch was found. Watch it; a night scene can cause this.</p>}</details>}
        </Card>
        <Card title="Caption">
          <div className="form">
            <label>Caption<textarea rows={6} value={caption} maxLength={2200} onChange={(e) => setCaption(e.target.value)} /></label>
            <label>Hashtags<textarea value={tags} onChange={(e) => setTags(e.target.value)} /></label>
            {m.meta.credits?.length > 0 && <p className="small muted" style={{ margin: 0 }}>Photo credits added automatically: {m.meta.credits.join("; ")}</p>}
            <div className="scene-tools">
              <ActionButton kind="sm" onClick={() => navigator.clipboard.writeText(`${caption}\n\n${hashtags.join(" ")}`)}>Copy</ActionButton>
              <ActionButton kind="sm" onClick={async () => set(await api(`/api/studio/projects/${p.id}`, { method: "PATCH", json: { story: { caption, hashtags } } }))}>Save</ActionButton>
            </div>
          </div>
        </Card>
        {video && <Card title="Publish">
          {p.reel ? <p style={{ marginTop: 0 }}><Badge value={p.reel.status} /> {p.reel.status === "pending_approval" ? <Link href="/approvals">Review it in the approval queue</Link> : <Link href={`/reels/${p.reel.id}`}>Open the post</Link>}</p> : <p className="small muted" style={{ marginTop: 0 }}>Send it to the approval queue. After approval you choose when it goes to Instagram.</p>}
          {p.config.aspect === "9:16" ? <ActionButton kind={p.reel ? "" : "primary"} disabled={busy} onClick={async () => { await post(`projects/${p.id}/send`, { caption, hashtags }); await reload(); }}>{p.reel ? "Send this version" : "Send for approval"}</ActionButton> : <p className="small muted">Instagram Reels need the vertical shape. Use “Copy as vertical”.</p>}
          <p className="small muted">For YouTube Shorts, download the MP4 and upload it there. Direct YouTube posting isn’t connected.</p>
        </Card>}
        {!video && <Card title="Publish"><Empty>Download the slides and post them in the Instagram app. Automatic posting covers Reels only.</Empty></Card>}
      </div>
    </div>
  );
}
