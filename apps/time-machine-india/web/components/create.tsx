"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { ActionButton, Card } from "@/components/ui";
import { EXAMPLES, FormatCards, post, Select, Upload, useOptions } from "@/components/studio";

/** Idea, format and settings. `only` fixes the format for the reel, carousel and story pages. */
export default function Create({ only, initial = "reel", long }: { only?: string; initial?: string; long?: boolean }) {
  const router = useRouter();
  const o = useOptions();
  const [idea, setIdea] = useState("");
  const [format, setFormat] = useState(only ?? initial);
  const [c, setC] = useState<any>({});
  const [refs, setRefs] = useState<any[]>([]);
  const [brand, setBrand] = useState("");
  const [custom, setCustom] = useState(false);
  useEffect(() => { const x = sessionStorage.getItem("tm_idea"); if (x) { setIdea(x); sessionStorage.removeItem("tm_idea"); } }, []);
  if (!o) return <div className="skeleton" />;
  const d = { language: "en", style: "cinematic", tone: "Inspiring", duration: 30, platform: "Instagram", audience: "", ...o.preferences, aspect: o.formats[format].aspect, requirements: "", ...(long ? { platform: "YouTube", aspect: "16:9", duration: 300, style: o.preferences.style ?? "documentary" } : {}), ...c };
  const lengths: number[] = long ? o.long_durations : o.durations;
  const lengthName = (s: number) => (s >= 120 && s % 60 === 0 ? `${s / 60} minutes` : `${s} seconds`);
  const set = (k: string) => (v: any) => setC({ ...c, [k]: v });
  const video = format === "reel" || format === "package";
  const create = async (writeBrief: boolean) => {
    await api("/api/studio/preferences", { method: "PUT", json: { language: d.language, style: d.style, tone: d.tone, audience: d.audience, platform: long ? o.preferences.platform : d.platform, duration: long ? o.preferences.duration : Number(d.duration), format } });
    const p = await post("projects", { idea, format, brand_id: brand === "" ? null : Number(brand), write_brief: writeBrief,
      config: { language: d.language, style: d.style, custom_style: d.custom_style ?? "", tone: d.tone, duration: Number(d.duration), platform: d.platform, audience: d.audience, aspect: d.aspect, requirements: d.requirements, references: refs.map((r) => r.id), auto: !!d.auto, auto_clips: !!d.auto_clips } });
    router.push(`/projects/${p.id}/${writeBrief ? "brief" : p.step}`);
  };
  return (
    <>
      <div className="prompt">
        <label htmlFor="idea">What would you like to create today?</label>
        <textarea id="idea" value={idea} maxLength={4000} placeholder={EXAMPLES[2]} onChange={(e) => setIdea(e.target.value)} />
        <div className="row gap">
          <Upload accept="image/*,video/mp4,video/quicktime,video/webm,audio/*,.pdf,.docx,.txt,.md" fields={{ role: "reference" }} onDone={(m) => setRefs((r) => [...r, m])}>Add a file</Upload>
          <span className="small muted">Photos, clips, audio, scripts or documents for the AI to use</span>
          {refs.map((r) => <button key={r.id} className="chip on" onClick={() => setRefs(refs.filter((x) => x.id !== r.id))} aria-label={`Remove ${r.name}`}>{r.name} ×</button>)}
        </div>
      </div>
      {!only && <FormatCards value={format} onChange={(f) => { setFormat(f); const { aspect: _a, ...rest } = c; setC(rest); }} />}
      <Card title="Settings" className={only ? "spaced" : ""}>
        <div className="form f3">
          <Select label="Language" value={d.language} options={o.languages} onChange={set("language")} />
          <Select label="Visual style" value={d.style} options={o.styles} onChange={set("style")} />
          <Select label="Tone" value={d.tone} options={o.tones} onChange={set("tone")} />
          <Select label="Platform" value={d.platform} options={o.platforms} onChange={(v) => setC({ ...c, platform: v, ...(format === "reel" && v === "YouTube" ? { aspect: "16:9" } : {}) })} />
          <Select label="Shape" value={d.aspect} options={o.aspects} onChange={set("aspect")} />
          {video && (custom
            ? <label>Length in seconds (5 to {o.max_seconds})<input type="number" min={5} max={o.max_seconds} value={d.duration} onChange={(e) => set("duration")(e.target.value)} /></label>
            : <Select label="Length" value={String(d.duration)} options={{ ...Object.fromEntries(lengths.map((s) => [String(s), lengthName(s)])), ...(lengths.includes(Number(d.duration)) ? {} : { [String(d.duration)]: lengthName(Number(d.duration)) }), custom: "Custom length" }} onChange={(v) => (v === "custom" ? setCustom(true) : set("duration")(v))} />)}
          <label>Audience<input value={d.audience} maxLength={300} placeholder="For example: first-time founders" onChange={(e) => set("audience")(e.target.value)} /></label>
          <Select label="Brand" value={brand} options={{ "": o.brands.find((b: any) => b.is_default) ? `Default: ${o.brands.find((b: any) => b.is_default).name}` : "None", ...Object.fromEntries(o.brands.map((b: any) => [String(b.id), b.name])) }} onChange={setBrand} />
          <label>Your own style words<input value={d.custom_style ?? ""} maxLength={300} placeholder="Optional" onChange={(e) => set("custom_style")(e.target.value)} /></label>
        </div>
        <label style={{ marginTop: 12 }}>Anything it must include or avoid<textarea value={d.requirements} maxLength={2000} placeholder="Optional" onChange={(e) => set("requirements")(e.target.value)} /></label>
        {format !== "image" && format !== "package" && <div style={{ marginTop: 12 }}>
          <label className="check"><input type="checkbox" checked={!!d.auto} onChange={(e) => set("auto")(e.target.checked)} />Make everything automatically, without asking me to approve the brief</label>
          {d.auto && <p className="small muted" style={{ margin: "4px 0 0 24px" }}>This spends money on pictures{format === "reel" ? " and voice" : ""} straight away. It still stops for you to check facts when the subject needs research.</p>}
          {d.auto && format === "reel" && o.providers.video.ready && <label className="check" style={{ margin: "6px 0 0 24px" }}><input type="checkbox" checked={!!d.auto_clips} onChange={(e) => set("auto_clips")(e.target.checked)} />Also turn every scene into an AI video clip (costs more)</label>}
        </div>}
      </Card>
      {long && <div className="alert info">A long video is planned in chapters, then written chapter by chapter. A {lengthName(Number(d.duration))} video needs about {Math.round(Number(d.duration) / 9)} pictures{o.prices?.image ? `, roughly $${(Math.round(Number(d.duration) / 9) * o.prices.image).toFixed(2)}` : ""}, and takes about as long to assemble as it plays. You approve each step first.</div>}
      {!o.providers.text.ready && <div className="alert warn">Writing needs an AI provider for text. <Link href="/settings/ai">See what to add</Link>. You can still start an empty project.</div>}
      <div className="row gap">
        {format === "image" && <button className="btn primary" disabled={idea.trim().length < 3} onClick={() => { sessionStorage.setItem("tm_idea", idea); router.push("/image-studio"); }}>Open Image Studio</button>}
        <ActionButton kind={format === "image" ? "" : "primary"} disabled={idea.trim().length < 3 || !o.providers.text.ready} onClick={() => create(true)}>{format === "image" ? "Write a brief first" : d.auto ? "Start creating" : "Write the brief"}</ActionButton>
        {format !== "image" && format !== "package" && <ActionButton kind="ghost" disabled={idea.trim().length < 3} onClick={() => create(false)}>Start empty and write it myself</ActionButton>}
      </div>
    </>
  );
}
