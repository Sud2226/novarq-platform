"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { api, fmtDate, useApi } from "@/lib/api";
import { ActionButton, Badge, Card, Empty, ErrorBox, PageHead } from "@/components/ui";

const STAGES = ["script", "storyboard", "images", "voice", "video", "render", "caption"];

export default function ReelStudio() {
  const { id } = useParams<{ id: string }>();
  const reel = useApi(`/api/reels/${id}`, { poll: 2500, pollWhile: (d: any) => !d || d.status === "generating" || (d.publish_jobs ?? []).some((p: any) => p.status === "publishing") });
  const r = reel.data;
  if (!r) return <><ErrorBox error={reel.error} />{!reel.error && <p className="muted">Loading…</p>}</>;
  const generating = r.status === "generating";
  const studio = r.render_meta?.studio_project; // made in the universal studio: edited there, approved and published here
  return (
    <>
      <PageHead
        title={r.title || r.episode.title}
        sub={studio ? "Made in the studio" : `${r.series.code} · ${r.series.title} · Part ${r.episode.number} · reel #${r.id}`}
        actions={<>
          <Badge value={r.status} />
          {studio ? <Link className="btn" href={`/projects/${studio}`}>Open the project</Link> : <RerunMenu id={r.id} disabled={generating || r.status === "published"} onDone={reel.reload} />}
        </>}
      />
      <ErrorBox error={reel.error} />
      {r.error && <div className="alert bad"><b>Generation failed</b><pre>{r.error}</pre></div>}
      {!studio && <Card title="Production pipeline">
        <div className="stages">
          {STAGES.map((s) => {
            const st = r.stages?.[s] ?? {};
            return (
              <div className="stage" key={s}>
                <b>{s}</b>
                <Badge value={st.status ?? "pending"} />
                {st.provider && <div className="prov">{st.provider}</div>}
                {st.note && <div className="prov">{st.note}</div>}
                {st.error && <div className="err-inline">{st.error}</div>}
                {st.warnings?.length > 0 && <div className="prov" style={{ color: "var(--warn)" }}>{st.warnings.join(" · ")}</div>}
              </div>
            );
          })}
        </div>
      </Card>}
      <div className="studio">
        <div>
          <Card title="Preview">
            {r.video_url && !generating ? (
              <video className="player" src={r.video_url} poster={r.cover_url} controls playsInline preload="metadata" />
            ) : (
              <div className="player row" style={{ justifyContent: "center" }}><span className="muted">{generating ? "Rendering…" : "No render yet"}</span></div>
            )}
            {r.render_meta?.probe && (
              <div className="small" style={{ marginTop: 10 }}>
                <div className="muted">v{r.render_meta.version} · {r.render_meta.probe.width}×{r.render_meta.probe.height} · {r.render_meta.probe.fps} fps · {r.render_meta.probe.duration.toFixed(1)} s · {r.render_meta.probe.size_mb} MB</div>
                <div className="chips" style={{ marginTop: 6 }}>
                  {Object.entries(r.render_meta.spec_check ?? {}).map(([k, ok]) => <Badge key={k} value={k.replace(/_/g, " ")} tone={ok ? "good" : "bad"} />)}
                </div>
                <div className="muted" style={{ marginTop: 6 }}>Images: {r.render_meta.engines?.images?.join(", ")} {r.render_meta.engines?.video?.length ? ` · AI video: ${r.render_meta.engines.video.join(", ")}` : ""} · Voice: {r.render_meta.engines?.voice} · Music: {r.render_meta.music}</div>
                <a href={r.video_url} download className="btn sm" style={{ display: "inline-block", marginTop: 8 }}>Download MP4</a>
                <MusicPicker r={r} onDone={reel.reload} />
              </div>
            )}
          </Card>
          <ApprovalPanel r={r} onDone={reel.reload} />
          <SchedulePanel r={r} onDone={reel.reload} />
        </div>
        <div>
          {!studio && <><ScriptEditor r={r} onDone={reel.reload} />
          <Card title="Storyboard">
            {!r.storyboard?.scenes?.length ? <Empty>Storyboard appears after the script stage.</Empty> :
              r.storyboard.scenes.map((sc: any) => (
                <div className="scene" key={sc.idx}>
                  {sc.image_url ? <img src={sc.image_url} alt="" /> : <div />}
                  <div className="small">
                    <div className="row gap"><span className="beat">{sc.beat.replace("_", " ")}</span>
                      {sc.start != null && <span className="mono muted">{sc.start.toFixed(1)}–{sc.end.toFixed(1)}s</span>}
                      <span className="muted">{sc.camera} · {sc.transition} in · {sc.motif}</span></div>
                    {sc.headline && <div><b>{sc.headline}</b>{sc.kicker ? <span className="muted"> · {sc.kicker}</span> : null}</div>}
                    {sc.narration && <div>{sc.narration}</div>}
                    {sc.image_prompt && <div className="muted">Image prompt: {sc.image_prompt}</div>}
                    {sc.voice_url && <audio src={sc.voice_url} controls style={{ height: 28, marginTop: 4 }} />}
                  </div>
                </div>
              ))}
          </Card>
          <Card title="Facts & sources used">
            {!r.facts?.length ? <Empty>No facts yet.</Empty> : r.facts.map((f: any) => (
              <div key={f.id} style={{ marginBottom: 10 }}>
                <div><b className="mono">{f.year}</b> {f.title} <Badge value={f.scope} tone="info" /></div>
                <div className="small">{f.claim}</div>
                <div className="small">{f.sources.map((s: any) => <a key={s.url} href={s.url} target="_blank" rel="noreferrer" style={{ marginRight: 10 }}>↗ {s.publisher || s.url}</a>)}</div>
              </div>
            ))}
          </Card></>}
          <CaptionEditor r={r} onDone={reel.reload} />
          <Card title="Publishing history">
            {!r.publish_jobs?.length ? <Empty>Not scheduled yet.</Empty> : (
              <table><thead><tr><th>Job</th><th>When (IST)</th><th>Status</th><th>Result</th></tr></thead><tbody>
                {r.publish_jobs.map((p: any) => (
                  <tr key={p.id}>
                    <td className="mono">#{p.id}</td><td>{fmtDate(p.scheduled_at)}</td><td><Badge value={p.status} /> <span className="muted small">{p.attempts} attempt(s)</span></td>
                    <td className="small">{p.permalink ? <a href={p.permalink} target="_blank" rel="noreferrer">View on Instagram ↗</a> : p.last_error || "—"}</td>
                  </tr>
                ))}
              </tbody></table>
            )}
          </Card>
          <Card title="Approval history">
            {!r.approvals?.length ? <Empty>No decisions yet.</Empty> : r.approvals.map((a: any) => (
              <div key={a.id} className="small" style={{ marginBottom: 6 }}><Badge value={a.decision} /> by {a.decided_by} · {fmtDate(a.decided_at)} · <span className="mono muted">{a.video_key.split("/").pop()}</span> {a.note && `— ${a.note}`}</div>
            ))}
          </Card>
        </div>
      </div>
    </>
  );
}

function RerunMenu({ id, disabled, onDone }: { id: number; disabled: boolean; onDone: () => void }) {
  const [stage, setStage] = useState("images");
  return (
    <div className="row gap">
      <select value={stage} onChange={(e) => setStage(e.target.value)} style={{ width: 150 }} disabled={disabled}>
        {STAGES.map((s) => <option key={s} value={s}>from {s}</option>)}
      </select>
      <ActionButton disabled={disabled} confirm="Re-running creates a new render and voids any approval or schedule for this reel. Continue?"
        onClick={async () => { await api(`/api/reels/${id}/run`, { method: "POST", json: { from_stage: stage } }); onDone(); }}>Re-run</ActionButton>
    </div>
  );
}

function ApprovalPanel({ r, onDone }: { r: any; onDone: () => void }) {
  const [note, setNote] = useState("");
  if (!["pending_approval", "rejected", "approved", "scheduled"].includes(r.status)) return null;
  return (
    <Card title="Review">
      {r.status === "pending_approval" || r.status === "rejected" ? (
        <>
          <p className="small muted" style={{ marginTop: 0 }}>Watch the full preview and check the sources before approving. Approval covers this exact file; any re-render or caption edit needs a new approval.</p>
          <textarea placeholder="Note (optional)" value={note} onChange={(e) => setNote(e.target.value)} />
          <div className="row gap" style={{ marginTop: 10 }}>
            <ActionButton kind="good" onClick={async () => { await api(`/api/reels/${r.id}/approve`, { method: "POST", json: { note, editor: "editor" } }); onDone(); }}>Approve this render</ActionButton>
            <ActionButton kind="danger" onClick={async () => { await api(`/api/reels/${r.id}/reject`, { method: "POST", json: { note, editor: "editor" } }); onDone(); }}>Reject</ActionButton>
          </div>
        </>
      ) : <p className="small" style={{ margin: 0 }}><Badge value="approved" /> This render is approved{r.status === "scheduled" ? " and scheduled" : ""}.</p>}
    </Card>
  );
}

function SchedulePanel({ r, onDone }: { r: any; onDone: () => void }) {
  const accts = useApi("/api/instagram/accounts");
  const active = (accts.data?.accounts ?? []).filter((a: any) => a.active);
  const tomorrow = new Date(Date.now() + 86400000).toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });
  const [account, setAccount] = useState<number | "">("");
  const [date, setDate] = useState(tomorrow);
  const [time, setTime] = useState("19:30");
  useEffect(() => { if (active.length && account === "") setAccount(active[0].id); }, [active, account]);
  if (r.status !== "approved") return null;
  if (!active.length) return <Card title="Schedule"><p className="small muted" style={{ margin: 0 }}>Connect an Instagram professional account on the <Link href="/instagram">Instagram</Link> page to schedule.</p></Card>;
  return (
    <Card title="Schedule (Asia/Kolkata)">
      <div className="form">
        <label>Account<select value={account} onChange={(e) => setAccount(Number(e.target.value))}>{active.map((a: any) => <option key={a.id} value={a.id}>@{a.username}</option>)}</select></label>
        <div className="form f2"><label>Date<input type="date" value={date} onChange={(e) => setDate(e.target.value)} /></label><label>Time (IST)<input type="time" value={time} onChange={(e) => setTime(e.target.value)} /></label></div>
        <div className="row gap">
          <ActionButton kind="primary" onClick={async () => { await api(`/api/reels/${r.id}/schedule`, { method: "POST", json: { account_id: account, date, time } }); onDone(); }}>Schedule</ActionButton>
          <ActionButton kind="danger" confirm={`Publish this reel to @${active.find((a: any) => a.id === account)?.username} on Instagram right now? This posts publicly and can't be undone from here.`}
            onClick={async () => { await api(`/api/reels/${r.id}/publish-now`, { method: "POST", json: { account_id: account, confirm: true } }); onDone(); }}>Publish now</ActionButton>
        </div>
      </div>
    </Card>
  );
}

function ScriptEditor({ r, onDone }: { r: any; onDone: () => void }) {
  const [scenes, setScenes] = useState<any[]>([]);
  const [dirty, setDirty] = useState(false);
  useEffect(() => { if (!dirty) setScenes((r.script?.scenes ?? []).map((s: any) => ({ ...s }))); }, [r.script, dirty]);
  if (!scenes.length) return <Card title="Script"><Empty>{r.status === "generating" ? "Writing…" : "No script yet."}</Empty></Card>;
  const upd = (i: number, k: string, v: string) => { const c = [...scenes]; c[i] = { ...c[i], [k]: v }; setScenes(c); setDirty(true); };
  return (
    <Card title={`Script · ${r.script?.engine ?? ""}`} actions={dirty ? <>
      <ActionButton kind="primary" onClick={async () => {
        await api(`/api/reels/${r.id}/script`, { method: "PUT", json: { scenes: scenes.map((s) => ({ narration: s.narration ?? "", on_screen_text: s.on_screen_text ?? "", kicker: s.kicker ?? "" })) } });
        setDirty(false); onDone();
      }}>Save & validate</ActionButton>
      <button className="btn ghost" onClick={() => setDirty(false)}>Discard</button></> : <span className="muted small">Edit, save, then re-run from “storyboard”.</span>}>
      {scenes.map((s, i) => (
        <div key={i} className="scene" style={{ gridTemplateColumns: "120px 1fr" }}>
          <div><span className="beat">{s.beat.replace("_", " ")}</span>{s.fact_ids?.length ? <div className="mono muted small">{s.fact_ids.join(", ")}</div> : null}</div>
          <div className="form">
            {s.beat !== "end_card" && <textarea value={s.narration ?? ""} onChange={(e) => upd(i, "narration", e.target.value)} />}
            <div className="form f2">
              <input value={s.on_screen_text ?? ""} placeholder="On-screen text" onChange={(e) => upd(i, "on_screen_text", e.target.value)} />
              {s.beat === "nostalgia" && <input value={s.kicker ?? ""} placeholder="Year chip" onChange={(e) => upd(i, "kicker", e.target.value)} />}
            </div>
          </div>
        </div>
      ))}
    </Card>
  );
}

function CaptionEditor({ r, onDone }: { r: any; onDone: () => void }) {
  const [caption, setCaption] = useState(r.caption ?? "");
  const [tags, setTags] = useState((r.hashtags ?? []).join(" "));
  useEffect(() => { setCaption(r.caption ?? ""); setTags((r.hashtags ?? []).join(" ")); }, [r.caption, r.hashtags]);
  const total = caption.length + tags.length + 2;
  return (
    <Card title="Caption & hashtags" actions={<span className={`small ${total > 2200 ? "err-inline" : "muted"}`}>{total}/2200</span>}>
      <textarea value={caption} onChange={(e) => setCaption(e.target.value)} style={{ minHeight: 150 }} />
      <input value={tags} onChange={(e) => setTags(e.target.value)} style={{ marginTop: 8 }} />
      <div className="row gap" style={{ marginTop: 10 }}>
        <ActionButton disabled={r.status === "published"}
          confirm={["approved", "scheduled"].includes(r.status) ? "Changing the caption voids the current approval (and cancels any schedule). Continue?" : undefined}
          onClick={async () => { await api(`/api/reels/${r.id}`, { method: "PATCH", json: { caption, hashtags: tags.split(/\s+/).filter(Boolean) } }); onDone(); }}>Save caption</ActionButton>
      </div>
    </Card>
  );
}

function MusicPicker({ r, onDone }: { r: any; onDone: () => void }) {
  const music = useApi<any[]>("/api/assets?kind=music");
  if (!music.data?.length) return null;
  return (
    <label style={{ marginTop: 10 }}>Music bed (re-run from “render” to apply)
      <select value={r.music_asset_id ?? ""} disabled={r.status === "published" || r.status === "generating"} onChange={async (e) => {
        await api(`/api/reels/${r.id}`, { method: "PATCH", json: { music_asset_id: e.target.value ? Number(e.target.value) : null } });
        onDone();
      }}>
        <option value="">Original synthesised score</option>
        {music.data.map((m) => <option key={m.id} value={m.id}>{m.label} (licensed)</option>)}
      </select>
    </label>
  );
}
