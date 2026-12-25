"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, fmtDate, fmtNum, useApi } from "@/lib/api";
import { ActionButton, Badge, Card, Empty, ErrorBox, PageHead } from "@/components/ui";
import { Dialog, Select } from "@/components/studio";
import { Plat, social, useSocial, Who } from "@/components/social";

const STATE: Record<string, [string, string]> = { connected: ["Connected", "good"], needs_reauth: ["Sign in again", "bad"], limited: ["Can’t publish", "warn"], problem: ["Check needed", "warn"], disconnected: ["Disconnected", "muted"] };
const ABOUT: Record<string, string> = {
  instagram: "Business or Creator accounts. Personal accounts can’t be posted to by any app; switching to Creator in the Instagram app is free.",
  youtube: "Any YouTube channel you manage. To add a second channel, connect again and choose the other one.",
  facebook: "Facebook Pages where you can create content. Personal profiles can’t be posted to by any app.",
};

async function begin(platform: string, a?: any) {
  const r = platform === "instagram" ? await api(`/api/instagram/connect?return_to=/accounts${a ? `&account_id=${a.ig_id}` : ""}`) : await social(`connect/${platform}${a ? `?reconnect=${a.id}` : ""}`);
  window.location.assign(r.url);
}

function Edit({ a, o, onClose, onSaved }: { a: any; o: any; onClose: () => void; onSaved: () => void }) {
  const d = a.defaults;
  const [label, setLabel] = useState(a.label);
  const [limit, setLimit] = useState(String(a.daily_limit));
  const [tags, setTags] = useState((d.hashtags ?? []).join(" "));
  const [times, setTimes] = useState<string[]>(d.queue_times ?? o.queue_times);
  const [x, setX] = useState<any>({ category: d.category ?? "", privacy: d.privacy ?? "public", made_for_kids: d.made_for_kids ?? null, share_to_feed: d.share_to_feed ?? true });
  const [shared, setShared] = useState(a.shared);
  return (
    <Dialog title={`Settings for ${a.name}`} onClose={onClose}>
      <div className="form f2">
        <label>Your own name for it<input value={label} maxLength={120} placeholder={a.name} onChange={(e) => setLabel(e.target.value)} /></label>
        <label>Most posts in 24 hours<input type="number" min={1} max={100} value={limit} onChange={(e) => setLimit(e.target.value)} /></label>
        <label>Hashtags to add to every post<input value={tags} placeholder="#Mumbai #Nostalgia" onChange={(e) => setTags(e.target.value)} /></label>
        <div><span className="small muted">Queue times. “Add to queue” uses the next free one.</span>
          <div className="row gap" style={{ marginTop: 5 }}>{times.map((t, i) => <span key={i} className="row" style={{ gap: 4 }}><input type="time" value={t} aria-label={`Queue time ${i + 1}`} style={{ width: 118 }} onChange={(e) => setTimes(times.map((v, j) => (j === i ? e.target.value : v)))} />{times.length > 1 && <button className="btn sm ghost" aria-label="Remove time" onClick={() => setTimes(times.filter((_, j) => j !== i))}>×</button>}</span>)}
            {times.length < 12 && <button className="btn sm" onClick={() => setTimes([...times, "12:00"])}>Add</button>}</div></div>
        {a.platform === "youtube" && <>
          <Select label="Usual category" value={x.category} options={{ "": "Let the AI choose", ...o.categories }} onChange={(v) => setX({ ...x, category: v })} />
          <Select label="Who can see new videos" value={x.privacy} options={{ public: "Everyone", unlisted: "Anyone with the link", private: "Only me" }} onChange={(v) => setX({ ...x, privacy: v })} />
          <Select label="Are your videos made for children?" value={String(x.made_for_kids)} options={{ null: "Ask me every time", false: "No, not made for children", true: "Yes, made for children" }} onChange={(v) => setX({ ...x, made_for_kids: v === "null" ? null : v === "true" })} /></>}
      </div>
      {a.platform === "instagram" && <label className="check" style={{ marginTop: 12 }}><input type="checkbox" checked={x.share_to_feed} onChange={(e) => setX({ ...x, share_to_feed: e.target.checked })} />Show Reels in the main feed as well</label>}
      {a.mine && <label className="check" style={{ marginTop: 12 }}><input type="checkbox" checked={shared} onChange={(e) => setShared(e.target.checked)} />Share with the team: everyone who uses this app can post to it and see its results</label>}
      <div style={{ marginTop: 16 }}><ActionButton kind="primary" onClick={async () => {
        await social(`accounts/${a.id}`, { label, daily_limit: Number(limit), defaults: { ...x, hashtags: tags.split(/\s+/).filter(Boolean), queue_times: times }, ...(a.mine ? { shared } : {}) }, "PATCH");
        onSaved(); onClose();
      }}>Save</ActionButton></div>
    </Dialog>
  );
}

export default function Accounts() {
  const { data, error, reload } = useApi("/api/social/accounts");
  const o = useSocial();
  const [flash, setFlash] = useState<[string, string][]>([]);
  const [edit, setEdit] = useState<any>(null);
  useEffect(() => {
    const q = new URLSearchParams(window.location.search), f: [string, string][] = [];
    if (q.get("connected")) f.push(["good", `Connected: ${q.get("connected")}`]);
    if (q.get("warning")) f.push(["warn", q.get("warning")!]);
    if (q.get("error")) f.push(["bad", q.get("error")!]);
    if (f.length) { setFlash(f); window.history.replaceState(null, "", window.location.pathname); }
  }, []);
  if (!data || !o) return error ? <ErrorBox error={error} /> : <div className="skeleton" />;
  return (
    <>
      <PageHead title="Social media accounts" sub="Connect as many accounts as you like. You sign in at the platform itself; this app never sees your password." />
      {flash.map(([tone, text]) => <div key={text} className={`alert ${tone}`} role="status">{text}</div>)}
      {Object.entries(o.labels as Record<string, string>).map(([p, label]) => {
        const rows = data.items.filter((a: any) => a.platform === p), missing = o.connect[p];
        return (
          <Card key={p} title={<span className="row gap"><Plat name={p} />{label}</span>} actions={<ActionButton kind={rows.some((a: any) => a.active) ? "" : "primary"} disabled={!!missing} onClick={() => begin(p)}>{rows.some((a: any) => a.active) ? "Connect another" : `Connect ${label}`}</ActionButton>}>
            <p className="small muted" style={{ marginTop: 0 }}>{ABOUT[p]}</p>
            {missing && <div className="alert warn">{missing} <Link href={p === "instagram" ? "/settings/integrations/instagram" : "/settings/connections"}>Open the setup steps</Link></div>}
            {!rows.length && !missing && <Empty>No {label} account yet.</Empty>}
            <div className="acc-grid">{rows.map((a: any) => (
              <div className="card" key={a.id} style={{ background: "var(--panel-2)", opacity: a.active ? 1 : 0.65 }}>
                <div className="row" style={{ justifyContent: "space-between", gap: 10, flexWrap: "nowrap", alignItems: "flex-start" }}><Who a={{ ...a, name: a.label || a.name }} extra={<>{a.handle && `@${a.handle} · `}{a.account_type}</>} /><Badge value={STATE[a.status][0]} tone={STATE[a.status][1]} /></div>
                {a.problem && a.active && <div className="alert warn small" style={{ margin: 0 }}>{a.problem}</div>}
                {a.active && <dl className="facts small">
                  <div><dt>{p === "youtube" ? "Subscribers" : "Followers"}</dt><dd>{a.stats.followers == null ? "Not provided" : fmtNum(a.stats.followers)}</dd></div>
                  <div><dt>Access</dt><dd>{a.access}</dd></div>
                  <div><dt>Can publish</dt><dd>{a.can_publish ? a.formats.map((f: string) => o.formats[f]).join(", ") : "No"}</dd></div>
                  <div><dt>Last update</dt><dd>{a.last_sync_at ? fmtDate(a.last_sync_at) : "Never"}</dd></div>
                </dl>}
                <div className="row gap small muted">{a.is_default && a.active && <Badge value="Default" tone="info" />}{a.shared && <Badge value="Shared with the team" />}{!a.mine && <span>Connected by {a.owner_name}</span>}</div>
                <div className="scene-tools">
                  {a.can_manage && ["needs_reauth", "limited", "disconnected"].includes(a.status) && <ActionButton kind="sm primary" disabled={!!missing} onClick={() => begin(p, a.active ? a : undefined)}>{a.active ? "Sign in again" : "Connect again"}</ActionButton>}
                  {a.active && <><ActionButton kind="sm" onClick={async () => { try { await social(`accounts/${a.id}/refresh`); } finally { reload(); } }}>Refresh</ActionButton>
                    <Link className="btn sm" href={`/analytics?account=${a.id}`}>Results</Link>
                    {a.can_manage && <button className="btn sm" onClick={() => setEdit(a)}>Settings</button>}
                    {a.can_manage && !a.is_default && <ActionButton kind="sm ghost" onClick={async () => { await social(`accounts/${a.id}`, { is_default: true }, "PATCH"); reload(); }}>Make default</ActionButton>}
                    {a.can_manage && <ActionButton kind="sm ghost" confirm={`Disconnect ${a.name}? Its planned posts are cancelled. Posts already online stay online.`} onClick={async () => { const r = await social(`accounts/${a.id}/disconnect`); if (r.message) setFlash([["info", r.message]]); reload(); }}>Disconnect</ActionButton>}</>}
                </div>
              </div>))}</div>
          </Card>);
      })}
      <Card title="Not available yet"><ul className="plain">{Object.entries(o.planned as Record<string, string>).map(([k, why]) => <li key={k}><b>{{ linkedin: "LinkedIn", x: "X", pinterest: "Pinterest" }[k] ?? k}</b>: {why}.</li>)}</ul></Card>
      {edit && <Edit a={edit} o={o} onClose={() => setEdit(null)} onSaved={reload} />}
    </>
  );
}
