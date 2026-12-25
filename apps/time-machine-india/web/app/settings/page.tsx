"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { API, api, fmtDate, getToken, useApi } from "@/lib/api";
import { ActionButton, Badge, Card, Empty, ErrorBox, PageHead } from "@/components/ui";

export default function Settings() {
  const prov = useApi("/api/system/providers");
  const pol = useApi("/api/system/policy");
  const music = useApi<any[]>("/api/assets?kind=music");
  const [token, setToken] = useState("");
  useEffect(() => setToken(getToken()), []);
  const p = prov.data;
  return (
    <>
      <PageHead title="Settings & assets" sub={`API: ${API || "same origin (/api)"}`} />
      <Card title="Studio access">
        <div className="row gap">
          <input type="password" placeholder="STUDIO_API_TOKEN" value={token} onChange={(e) => setToken(e.target.value)} style={{ maxWidth: 360 }} />
          <button className="btn primary" onClick={() => { localStorage.setItem("tm_token", token); window.location.reload(); }}>Save token in this browser</button>
        </div>
      </Card>
      <ErrorBox error={prov.error || pol.error} />
      {p && (
        <Card title="Integrations">
          <Link href="/settings/integrations/instagram" className="integ-link" style={{ marginBottom: 14 }} data-testid="ig-integration-link">
            <span className="avatar" style={{ width: 38, height: 38, fontSize: 16 }}>IG</span>
            <span className="grow"><b>Instagram</b><div className="small muted">Meta app credentials, redirect URI, connected accounts, permissions and connection test</div></span>
            <Badge value={p.instagram.label ?? (p.instagram.configured ? "configured" : "not configured")} tone={p.instagram.status === "connected" ? "good" : ["validation_failed", "token_expired", "reauthorization_required", "integration_error"].includes(p.instagram.status) ? "bad" : p.instagram.configured ? "info" : "warn"} />
            <span className="muted">›</span>
          </Link>
          <Link href="/settings/connections" className="integ-link" style={{ marginBottom: 14 }}>
            <span className="avatar" style={{ width: 38, height: 38, fontSize: 16 }}>YF</span>
            <span className="grow"><b>YouTube and Facebook</b><div className="small muted">One-time setup so channels and Pages can be connected</div></span>
            <span className="muted">›</span>
          </Link>
          <Link href="/settings/ai" className="integ-link" style={{ marginBottom: 14 }}>
            <span className="avatar" style={{ width: 38, height: 38, fontSize: 16 }}>AI</span>
            <span className="grow"><b>AI providers and spending</b><div className="small muted">Test writing, pictures, clips and voice, and see this month's cost</div></span>
            <span className="muted">›</span>
          </Link>
          <p className="small muted" style={{ marginTop: 0 }}>The services below are read from the server environment:</p>
          <table><tbody>
            <tr><td>Research & scripts (LLM)</td><td><Badge value={p.llm.engine} tone={p.llm.engine === "offline" ? "warn" : "good"} /> {p.llm.model}</td></tr>
            <tr><td>Scene images</td><td><Badge value={p.images.engine} tone={p.images.engine === "procedural" ? "warn" : "good"} /> {p.images.model}</td></tr>
            <tr><td>AI video clips</td><td><Badge value={p.video_generation.configured ? "xai" : "off"} tone={p.video_generation.configured ? "good" : "info"} /> {p.video_generation.model} <span className="muted small">{p.video_generation.note}</span></td></tr>
            <tr><td>Voiceover</td><td><Badge value={p.tts.engine} tone={p.tts.engine === "none" ? "warn" : "good"} /></td></tr>
            <tr><td>Animation</td><td><Badge value={p.motion.engine} tone="good" /> <span className="muted small">{p.motion.note}</span></td></tr>
            <tr><td>Music</td><td><Badge value={p.music.engine} tone="good" /> <span className="muted small">{p.music.note}</span></td></tr>
            <tr><td>Storage</td><td><Badge value={p.storage.engine} tone="info" /> {p.storage.public ? <Badge value="public URL ready" tone="good" /> : <Badge value="no public URL" tone="warn" />}</td></tr>
            <tr><td>Background jobs</td><td><Badge value={p.jobs.engine} tone={p.jobs.engine === "celery" ? "good" : "warn"} /></td></tr>
          </tbody></table>
          {p.warnings.length > 0 && <div className="alert warn" style={{ marginTop: 14 }}><ul>{p.warnings.map((w: string) => <li key={w}>{w}</li>)}</ul></div>}
        </Card>
      )}
      {pol.data && <PolicyCard pol={pol.data} reload={pol.reload} />}
      <Card title="Licensed music library">
        <p className="small muted" style={{ marginTop: 0 }}>By default each reel gets original synthesised music. Upload only tracks you hold a licence for, and record the licence here.</p>
        <MusicUpload onDone={music.reload} />
        {!music.data?.length ? <Empty>No uploaded tracks.</Empty> : (
          <table><thead><tr><th>#</th><th>Track</th><th>Licence</th><th>Added</th></tr></thead><tbody>
            {music.data.map((m) => <tr key={m.id}><td className="mono">{m.id}</td><td>{m.label}<br /><audio src={m.url} controls style={{ height: 28 }} /></td><td className="small">{m.license}</td><td>{fmtDate(m.created_at)}</td></tr>)}
          </tbody></table>
        )}
      </Card>
    </>
  );
}

function PolicyCard({ pol, reload }: { pol: any; reload: () => void }) {
  const [confirm, setConfirm] = useState("");
  const save = async (json: any) => { await api("/api/system/policy", { method: "PUT", json }); reload(); };
  return (
    <Card title="Publishing & approval policy">
      <div className="form f3">
        <label>Reels per day (max)<input type="number" min={1} max={25} defaultValue={pol.max_posts_per_day} onBlur={(e) => save({ max_posts_per_day: Number(e.target.value) })} /></label>
        <label>Time zone<input defaultValue={pol.timezone} onBlur={(e) => save({ timezone: e.target.value })} /></label>
        <div className="col">
          <label className="check"><input type="checkbox" checked={pol.mark_ai_generated} onChange={(e) => save({ mark_ai_generated: e.target.checked })} />Apply Instagram's AI info label</label>
          <label className="check"><input type="checkbox" checked={pol.share_to_feed} onChange={(e) => save({ share_to_feed: e.target.checked })} />Also show reels in the main feed</label>
        </div>
      </div>
      <div className="alert info" style={{ marginTop: 14 }}>
        <b>Approval mode: {pol.mode === "approve_each" ? "approve every post (default)" : "automatic approval"}</b>
        {pol.mode === "approve_each" ? (
          <>
            <p className="small">Every reel needs a person to preview and approve it before it can be scheduled or published. You can switch to automatic approval, which approves every new render that passes the checks without anyone watching it first.</p>
            <div className="row gap">
              <input placeholder={`Type: ${pol.confirm_text_required}`} value={confirm} onChange={(e) => setConfirm(e.target.value)} style={{ maxWidth: 360 }} />
              <ActionButton kind="danger" disabled={confirm !== pol.confirm_text_required} confirm="Turn on automatic approval? New renders will be approved without a person reviewing them."
                onClick={() => save({ mode: "auto_approve", confirm_text: confirm })}>Enable automatic approval</ActionButton>
            </div>
          </>
        ) : (
          <>
            <p className="small">Confirmed {fmtDate(pol.policy_confirmed_at)}. New renders are approved automatically.</p>
            <ActionButton kind="good" onClick={() => save({ mode: "approve_each" })}>Return to approving every post</ActionButton>
          </>
        )}
      </div>
    </Card>
  );
}

function MusicUpload({ onDone }: { onDone: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [label, setLabel] = useState("");
  const [license, setLicense] = useState("");
  return (
    <div className="form f4" style={{ marginBottom: 14 }}>
      <label>Audio file<input type="file" accept="audio/*" onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></label>
      <label>Title<input value={label} onChange={(e) => setLabel(e.target.value)} /></label>
      <label>Licence (source, type, proof URL)<input value={license} onChange={(e) => setLicense(e.target.value)} /></label>
      <div className="row"><ActionButton kind="primary" disabled={!file || !label || license.length < 10} onClick={async () => {
        const fd = new FormData();
        fd.append("file", file!); fd.append("label", label); fd.append("license", license);
        await api("/api/assets/music", { method: "POST", body: fd });
        setFile(null); setLabel(""); setLicense(""); onDone();
      }}>Upload</ActionButton></div>
    </div>
  );
}
