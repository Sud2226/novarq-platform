"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { api, fmtDate, fmtNum, useApi } from "@/lib/api";
import { ActionButton, Badge, Card, ErrorBox } from "@/components/ui";
import { Icon } from "@/components/icons";
import { Dialog, post, Saved, Select, Upload } from "@/components/studio";
import { nice, PostActions, seconds, social, Status, tomorrow, useSocial, Who } from "@/components/social";

const STEPS: [string, string][] = [["accounts", "Accounts"], ["text", "Text and look"], ["when", "When"], ["review", "Review"]];
const OPEN = ["draft", "cancelled", "failed"];
const EVENTS: Record<string, string> = { queued: "Queued", scheduled: "Scheduled", started: "Started", processing: "Processing", published: "Published", will_retry: "Will try again", failed: "Failed", cancelled: "Cancelled", retried: "Tried again", publish_now: "Published early", needs_reauth: "Needs signing in" };

function Text({ t, o, p, setTarget }: { t: any; o: any; p: any; setTarget: (t: any) => void }) {
  const f = t.fields, lim = o.limits[t.account.platform], yt = t.account.platform === "youtube", r = t.review;
  const save = (fields: any) => social(`targets/${t.target_id}`, { fields }, "PATCH").then(setTarget);
  const list = (v: string, tag = false) => v.split(tag ? /[\s,]+/ : /\s*,\s*|\n/).filter(Boolean);
  const locked = !(["draft", "scheduled", "cancelled", "failed", "needs_reauth"].includes(t.status) && !(t.started && t.status !== "failed"));
  const full = [f.caption, (f.hashtags ?? []).join(" ")].filter(Boolean).join("\n\n").length;
  if (locked) return <p className="muted">This post has started, so its text can’t be changed here.</p>;
  return (
    <div className="form">
      {r?.errors.length > 0 && <div className="alert bad"><ul style={{ margin: 0 }}>{r.errors.map((e: string) => <li key={e}>{e}</li>)}</ul></div>}
      {r?.warnings.length > 0 && <div className="alert warn"><ul style={{ margin: 0 }}>{r.warnings.map((e: string) => <li key={e}>{e}</li>)}</ul></div>}
      {t.formats.length > 1 && <Select label="Post as" value={t.format} options={Object.fromEntries(t.formats.map((k: string) => [k, o.formats[k]]))} onChange={(v) => social(`targets/${t.target_id}`, { format: v }, "PATCH").then(setTarget)} />}
      {(yt || f.title !== undefined) && <Saved label={yt ? `Title (${(f.title ?? "").length} of 100)` : "Title"} value={f.title} max={yt ? 100 : 255} onSave={(v) => save({ title: v })} />}
      {yt ? <>
        <Saved label={`Description (${(f.description ?? "").length.toLocaleString("en-IN")} of 5,000)`} value={f.description} rows={8} max={5000} onSave={(v) => save({ description: v })} />
        <Saved label="Search tags, separated by commas" value={(f.tags ?? []).join(", ")} rows={2} onSave={(v) => save({ tags: list(v) })} />
        <div className="form f2">
          <Select label="Category" value={f.category ?? "22"} options={o.categories} onChange={(v) => save({ category: v })} />
          <Select label="Who can see it" value={f.privacy ?? "public"} options={{ public: "Everyone", unlisted: "Anyone with the link", private: "Only me" }} onChange={(v) => save({ privacy: v })} />
          <Select label="Is it made for children?" value={String(f.made_for_kids ?? null)} options={{ null: "Please choose", false: "No, not made for children", true: "Yes, made for children" }} onChange={(v) => save({ made_for_kids: v === "null" ? null : v === "true" })} />
        </div>
        <label className="check"><input type="checkbox" checked={f.notify !== false} onChange={(e) => save({ notify: e.target.checked })} />Tell subscribers about it</label>
      </> : t.format !== "story" && <>
        <Saved label="Caption" value={f.caption} rows={7} onSave={(v) => save({ caption: v })} />
        <Saved label="Hashtags" value={(f.hashtags ?? []).join(" ")} rows={2} onSave={(v) => save({ hashtags: list(v, true) })} />
        <span className={`counter ${full > lim.caption ? "over" : ""}`}>{full.toLocaleString("en-IN")} of {lim.caption.toLocaleString("en-IN")} characters{lim.hashtags && `, ${(f.hashtags ?? []).length} of ${lim.hashtags} hashtags`}</span>
        {t.format === "image" && <Saved label="Description for people who can’t see the picture" value={f.alt_text ?? ""} max={1000} onSave={(v) => save({ alt_text: v })} />}
        {t.account.platform === "instagram" && t.format === "reel" && <label className="check"><input type="checkbox" checked={f.share_to_feed !== false} onChange={(e) => save({ share_to_feed: e.target.checked })} />Show it in the main feed as well</label>}
      </>}
      {r?.note && <p className="small muted" style={{ margin: 0 }}>{r.note}</p>}
    </div>
  );
}

function Cover({ p, o, onChange }: { p: any; o: any; onChange: (p: any) => void }) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState(p.source.thumbnail_text ?? p.title.slice(0, 40));
  const pics = useApi(open && p.source.type === "project" ? `/api/studio/media?kind=image&project_id=${p.source.id}&page_size=40` : null).data?.items ?? [];
  const use = async (id: number) => { onChange(await social(`publications/${p.id}`, { cover_id: id }, "PATCH")); setOpen(false); };
  return (
    <>
      <button className="btn sm" onClick={() => setOpen(true)}>Change the thumbnail</button>
      {open && <Dialog title="Thumbnail" onClose={() => setOpen(false)}>
        <p className="small muted">Used on YouTube, on Instagram Reels and on Facebook videos. Facebook chooses its own for Reels.</p>
        {p.cover && <Card title="Add words to it"><div className="row gap"><input value={text} maxLength={60} onChange={(e) => setText(e.target.value)} aria-label="Words on the thumbnail" style={{ maxWidth: 340 }} />
          <ActionButton disabled={!text.trim()} onClick={async () => use((await post(`media/${p.cover.id}/compose`, { layers: [{ text, size: "large", position: "bottom" }], save: true })).id)}>Make it</ActionButton>
          {p.media[0].width > p.media[0].height ? null : <ActionButton disabled={!text.trim()} onClick={async () => use((await post(`media/${p.cover.id}/compose`, { layers: [{ text, size: "large", position: "bottom" }], aspect: "16:9", save: true })).id)}>Make it wide, for YouTube</ActionButton>}</div></Card>}
        <Upload accept="image/*" fields={{ role: "reference" }} onDone={(m) => use(m.id)}>Upload a picture</Upload>
        <div className="gallery" style={{ marginTop: 14 }}>{pics.map((m: any) => <button key={m.id} className="pick" onClick={() => use(m.id)}><img src={m.url} alt={m.name} loading="lazy" /></button>)}</div>
      </Dialog>}
    </>
  );
}

export default function PublishOne() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const o = useSocial();
  const all = useApi("/api/social/accounts").data?.items.filter((a: any) => a.active) ?? [];
  const [p, setP] = useState<any>(null);
  const [error, setError] = useState("");
  const [step, setStep] = useState("");
  const [pick, setPick] = useState(0);
  const [wish, setWish] = useState("");
  const [skipped, setSkipped] = useState<string[]>([]);
  const [plan, setPlan] = useState<Record<number, any>>({});
  const [sure, setSure] = useState(false);
  const load = useCallback(async () => { try { setP(await api(`/api/social/publications/${id}`)); setError(""); } catch (e: any) { setError(e.message); } }, [id]);
  useEffect(() => { load(); }, [load]);
  const busy = ["queued", "running"].includes(p?.job?.status);
  const moving = p?.targets.some((t: any) => ["queued", "uploading", "processing"].includes(t.status));
  useEffect(() => { if (!busy && !moving) return; const t = setInterval(load, busy ? 2500 : 6000); return () => clearInterval(t); }, [busy, moving, load]);
  useEffect(() => { if (p && !step) setStep(!p.targets.length ? "accounts" : p.targets.some((t: any) => t.status === "draft") ? "text" : "review"); }, [p, step]);
  if (!p || !o) return error ? <ErrorBox error={error} /> : <div className="skeleton" />;
  const setTarget = (t: any) => setP((x: any) => ({ ...x, targets: x.targets.map((y: any) => (y.target_id === t.target_id ? t : y)) }));
  const chosen = p.targets.map((t: any) => t.account.id), t = p.targets[Math.min(pick, p.targets.length - 1)];
  const waiting = p.targets.filter((x: any) => OPEN.includes(x.status)), when = (x: any) => plan[x.target_id] ?? { when: "at", at: tomorrow(o.timezone) };
  const setWhen = (x: any, v: any) => { setPlan({ ...plan, [x.target_id]: { ...when(x), ...v } }); setSure(false); };
  const toggle = async (a: any) => { const r = await social(`publications/${id}/accounts`, { account_ids: chosen.includes(a.id) ? chosen.filter((x: number) => x !== a.id) : [...chosen, a.id] }, "PUT"); setP(r); setSkipped(r.skipped); setPick(0); };
  const going = waiting.filter((x: any) => when(x).when !== "skip"), stop = going.filter((x: any) => x.review?.errors.length), twice = going.filter((x: any) => x.review?.duplicate && !when(x).allow_duplicate);
  const m = p.media[0], locked = (x: any) => !OPEN.includes(x.status);
  return (
    <>
      <div className="crumbs"><Link href="/publish">Publishing studio</Link></div>
      <div className="project-head">
        <input className="title-input grow" key={p.title} defaultValue={p.title} aria-label="Name of this post" maxLength={200} onBlur={async (e) => { if (e.target.value.trim() && e.target.value !== p.title) setP(await social(`publications/${id}`, { title: e.target.value }, "PATCH")); }} />
        <ActionButton kind="sm" onClick={async () => { const n = await social(`publications/${id}/duplicate`); router.push(`/publish/${n.id}`); }}>Duplicate</ActionButton>
      </div>
      <ol className="stepper" aria-label="Steps">{STEPS.map(([k, l], i) => <li key={k}>{k === "accounts" || p.targets.length ? <a href={`#${k}`} aria-current={step === k ? "step" : undefined} onClick={(e) => { e.preventDefault(); setStep(k); load(); }}><i>{i + 1}</i>{l}</a> : <span className="off"><i>{i + 1}</i>{l}</span>}</li>)}</ol>
      <div aria-live="polite">{busy && <div className="alert info"><span className="spinner" /> {(p.job.message || "Waiting for its turn").replace(/^./, (c: string) => c.toUpperCase())}…</div>}{p.job?.status === "failed" && <div className="alert bad">{p.job.error}</div>}</div>
      <div className="two">
        <div>
          {step === "accounts" && <Card title="Where should it go?">
            {!all.length && <p>No accounts are connected. <Link href="/accounts">Connect one</Link></p>}
            {Object.entries(o.labels as Record<string, string>).map(([k, label]) => { const rows = all.filter((a: any) => a.platform === k); return rows.length > 0 && <fieldset key={k} style={{ marginBottom: 16 }}><legend style={{ marginBottom: 6 }}>{label}</legend><div className="grid g2">{rows.map((a: any) => {
              const on = p.targets.find((x: any) => x.account.id === a.id), off = !a.can_publish && !on;
              return <label key={a.id} className={`pickrow ${off || (on && locked(on)) ? "off" : ""}`}><input type="checkbox" checked={!!on} disabled={off || (on && locked(on))} onChange={() => toggle(a).catch((e) => window.alert(e.message))} /><Who a={{ ...a, name: a.label || a.name }} sm extra={off ? a.problem || "Can’t publish" : on && locked(on) ? <Status value={on.status} /> : on ? on.format_label : undefined} /></label>; })}</div></fieldset>; })}
            {skipped.map((s) => <div className="alert warn" key={s}>{s}</div>)}
            {p.targets.length > 0 && <button className="btn primary" onClick={() => setStep("text")}>Continue</button>}
          </Card>}

          {step === "text" && t && <>
            <Card title="Write for each platform">
              <Saved label="What this post is about" value={p.text} rows={4} max={20000} hint="The AI only uses what is written here, so keep it true and complete." onSave={async (v) => setP(await social(`publications/${id}`, { text: v }, "PATCH"))} />
              <div className="row gap" style={{ marginTop: 10 }}><input value={wish} maxLength={1000} style={{ maxWidth: 360 }} placeholder="Optional wish: warmer, in Hindi, shorter" aria-label="Wish for the text" onChange={(e) => setWish(e.target.value)} />
                <ActionButton kind="primary" disabled={busy || !o.ai || !p.text.trim()} onClick={async () => { await social(`publications/${id}/write`, { wish }); await load(); }}>Write the text for {waiting.length === 1 ? "it" : `all ${waiting.length || ""}`}</ActionButton></div>
              {!o.ai && <p className="small muted">No AI provider for text is connected. You can write everything yourself below.</p>}
            </Card>
            <Card>
              <div className="tabs" role="tablist">{p.targets.map((x: any, i: number) => <button key={x.target_id} role="tab" aria-selected={i === Math.min(pick, p.targets.length - 1)} onClick={() => setPick(i)}><Icon name={x.account.platform} />{x.account.name}{x.review?.errors.length > 0 && <span className="mark-bad" aria-label="has a problem" />}</button>)}</div>
              <Text key={t.target_id} t={t} o={o} p={p} setTarget={setTarget} />
              {OPEN.includes(t.status) && t.aspects.length > 0 && <div style={{ marginTop: 14 }}><b className="small">Shape for this account</b>
                <div className="scene-tools" style={{ marginTop: 6 }}>{t.aspects.map((a: string) => <ActionButton key={a} kind="sm" disabled={busy} onClick={async () => { await social(`targets/${t.target_id}/fit`, { aspect: a }); await load(); }}>Make a {a} version</ActionButton>)}{t.override && <ActionButton kind="sm ghost" onClick={() => social(`targets/${t.target_id}`, { use_original: true }, "PATCH").then(setTarget)}>Use the original</ActionButton>}</div>
                <p className="small muted">The whole picture stays visible on a soft background; nothing is cut off or stretched. {p.source.type === "project" && p.kind === "video" && <>For a version composed again in another shape or length, <Link href={`/projects/${p.source.id}/preview`}>open the project</Link>.</>}</p></div>}
            </Card>
            <button className="btn primary" onClick={() => setStep("when")}>Continue</button>
          </>}

          {step === "when" && <Card title="When should each one go out?">
            {!waiting.length && <p>Everything is already planned or posted.</p>}
            {waiting.length > 1 && <div className="row gap" style={{ marginBottom: 14 }}><span className="small muted">Set all:</span>{[["now", "Now"], ["queue", "Next queue time"]].map(([k, l]) => <button key={k} className="btn sm" onClick={() => { setPlan(Object.fromEntries(waiting.map((x: any) => [x.target_id, { ...when(x), when: k }]))); setSure(false); }}>{l}</button>)}<button className="btn sm" onClick={() => { const first = when(waiting[0]).at; setPlan(Object.fromEntries(waiting.map((x: any) => [x.target_id, { ...when(x), when: "at", at: first }]))); setSure(false); }}>Same time as the first</button></div>}
            {waiting.map((x: any) => { const w = when(x); return <div className="part" key={x.target_id}><div className="row gap"><div className="grow" style={{ minWidth: 180 }}><Who a={x.account} sm /></div>
              <select value={w.when} aria-label={`When for ${x.account.name}`} style={{ width: 190 }} onChange={(e) => setWhen(x, { when: e.target.value })}><option value="now">Publish now</option><option value="at">Schedule</option><option value="queue">Add to queue</option><option value="skip">Keep as a draft</option></select>
              {w.when === "at" && <input type="datetime-local" value={w.at} aria-label={`Time for ${x.account.name}`} style={{ width: 220 }} onChange={(e) => setWhen(x, { at: e.target.value })} />}</div></div>; })}
            <p className="small muted">Times are in {o.timezone.replace("_", " ")}. Queue times are set per account under <Link href="/accounts">Social media accounts</Link>.</p>
            <button className="btn primary" onClick={() => { setStep("review"); load(); }}>Review</button>
          </Card>}

          {step === "review" && <>
            {waiting.length > 0 && <Card title="Check before it goes out">
              {going.map((x: any) => { const w = when(x), f = x.fields; return <div className="part" key={x.target_id}>
                <div className="row gap"><div className="grow"><Who a={x.account} sm extra={x.format_label} /></div><b className="small">{w.when === "now" ? "Now" : w.when === "queue" ? "Next queue time" : nice(w.at)}</b><button className="btn sm ghost" onClick={() => { setPick(p.targets.indexOf(x)); setStep("text"); }}>Edit</button></div>
                {x.format !== "story" && <p className="small" style={{ whiteSpace: "pre-wrap", margin: "8px 0", maxHeight: 130, overflow: "auto" }}>{x.account.platform === "youtube" ? <><b>{f.title}</b>{"\n"}{f.description}</> : <>{f.title && <><b>{f.title}</b>{"\n"}</>}{f.caption || <i className="muted">No caption</i>}{f.hashtags?.length > 0 && `\n\n${f.hashtags.join(" ")}`}</>}</p>}
                {x.review.errors.length === 0 ? <Badge value="Ready" tone="good" /> : x.review.errors.map((e: string) => <div key={e} className="field-err">{e}</div>)}
                {x.review.warnings.map((e: string) => <div key={e} className="small" style={{ color: "var(--warn)" }}>{e}</div>)}
                {x.review.duplicate && <label className="check" style={{ color: "var(--warn)" }}><input type="checkbox" checked={!!w.allow_duplicate} onChange={(e) => setWhen(x, { allow_duplicate: e.target.checked })} />{x.review.duplicate}. Post it again anyway</label>}
              </div>; })}
              {!going.length && <p className="muted">Everything is set to stay a draft.</p>}
              <label className="check" style={{ margin: "14px 0" }}><input type="checkbox" checked={sure} onChange={(e) => setSure(e.target.checked)} />I checked the content, the text and the accounts</label>
              <ActionButton kind="primary" disabled={!sure || !going.length || stop.length > 0 || twice.length > 0 || busy} onClick={async () => { const r = await social(`publications/${id}/confirm`, { confirm: true, items: going.map((x: any) => ({ target_id: x.target_id, timezone: o.timezone, ...when(x) })) }); setP(r); setSure(false); }}>{going.every((x: any) => when(x).when === "now") ? `Publish to ${going.length} ${going.length === 1 ? "account" : "accounts"}` : `Confirm ${going.length} ${going.length === 1 ? "post" : "posts"}`}</ActionButton>
            </Card>}
            {p.targets.filter((x: any) => x.status !== "draft").length > 0 && <Card title="Progress">{p.targets.filter((x: any) => x.status !== "draft").map((x: any) => <div className="part" key={x.target_id}>
              <div className="row gap"><div className="grow"><Who a={x.account} sm extra={x.format_label} /></div><Status value={x.status} /><span className="small muted">{nice(x.local)}</span></div>
              {["uploading", "processing"].includes(x.status) && <div className="bar-track"><i style={{ width: `${Math.max(5, x.progress)}%` }} /></div>}
              {x.error && x.status !== "published" && <div className="small field-err">{x.error}</div>}{x.note && <div className="small" style={{ color: "var(--warn)" }}>{x.note}</div>}
              {x.status === "published" && x.stats_at && <p className="small muted" style={{ margin: "6px 0" }}>{["views", "likes", "comments", "shares"].map((k) => `${k[0].toUpperCase()}${k.slice(1)}: ${x.metrics[k] == null ? "not provided" : fmtNum(x.metrics[k])}`).join(" · ")}</p>}
              <div style={{ marginTop: 8 }}><PostActions x={x} onDone={load} /></div>
              <details className="more"><summary>History</summary>{x.log.map((l: any, i: number) => <div key={i} className="small muted">{fmtDate(l.at)}: {EVENTS[l.event] ?? l.event}{l.detail && `. ${l.detail}`}</div>)}</details></div>)}</Card>}
          </>}
        </div>
        <Card title="Content">
          {p.kind === "video" ? <video className="big-video" style={{ maxHeight: 420 }} src={(t?.override?.[0] ?? m)?.url} poster={p.cover?.url} controls playsInline preload="metadata" /> : <div className={p.media.length > 1 ? "gallery" : ""} style={{ gridTemplateColumns: "1fr 1fr" }}>{(t?.override ?? p.media).map((x: any) => <img key={x.id} className="pic" src={x.url} alt={x.name} />)}</div>}
          {!m && <p className="field-err">The file was deleted.</p>}
          {m && <p className="small muted">{m.width} × {m.height}{m.duration && `, ${seconds(m.duration)}`}{t?.override && ". Showing the version for the chosen account."}</p>}
          {p.kind === "video" && <Cover p={p} o={o} onChange={setP} />}
          <label className="check small" style={{ marginTop: 12 }}><input type="checkbox" checked={p.ai_generated} onChange={async (e) => setP(await social(`publications/${id}`, { ai_generated: e.target.checked }, "PATCH"))} />Made or changed with AI. Instagram and YouTube show a label.</label>
          {p.confirmed_at && <p className="small muted">Confirmed by {p.confirmed_by}, {fmtDate(p.confirmed_at)}</p>}
        </Card>
      </div>
    </>
  );
}
