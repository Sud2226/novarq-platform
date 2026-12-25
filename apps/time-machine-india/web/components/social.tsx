"use client";

import Link from "next/link";
import { ReactNode, useState } from "react";
import { api, useApi } from "@/lib/api";
import { ActionButton, Badge } from "@/components/ui";
import { Icon } from "@/components/icons";
import { Dialog } from "@/components/studio";

export const social = (path: string, json: any = {}, method = "POST") => api(`/api/social/${path}`, { method, json });
export const useSocial = () => useApi("/api/social/options").data;

export const STATUS: Record<string, string> = {
  draft: "Draft", scheduled: "Scheduled", queued: "Queued", uploading: "Uploading", processing: "Processing", publishing: "Publishing", published: "Published", failed: "Failed", cancelled: "Cancelled", needs_reauth: "Sign in again",
};
export const Status = ({ value }: { value: string }) => <Badge value={STATUS[value] ?? value} tone={{ draft: "muted", scheduled: "info", queued: "info", uploading: "info", processing: "info", publishing: "info", published: "good", cancelled: "muted" }[value] ?? "bad"} />;

export const Plat = ({ name }: { name: string }) => <span className={`plat ${name}`}><Icon name={name} label={{ instagram: "Instagram", youtube: "YouTube", facebook: "Facebook" }[name] ?? name} /></span>;

export function Face({ a, sm }: { a: any; sm?: boolean }) {
  const [bad, setBad] = useState(false);
  return <span className={`face ${sm ? "sm" : ""}`}>{a.avatar_url && !bad ? <img src={a.avatar_url} alt="" referrerPolicy="no-referrer" onError={() => setBad(true)} /> : <i>{(a.name || "?")[0]}</i>}<Plat name={a.platform} /></span>;
}

export const Who = ({ a, sm, extra }: { a: any; sm?: boolean; extra?: ReactNode }) => (
  <span className="who"><Face a={a} sm={sm} /><div><b className={sm ? "small" : ""}>{a.name}</b><span className="small muted">{extra ?? (a.handle ? `@${a.handle}` : a.platform_label)}</span></div></span>
);

/** 2026-12-26T19:30 as "26 Dec, 7:30 pm". The server already sends local time. */
export function nice(local?: string | null, withDay = true) {
  if (!local) return "";
  const [d, t] = local.split("T");
  const [h, m] = t.split(":").map(Number);
  const time = `${h % 12 || 12}:${String(m).padStart(2, "0")} ${h < 12 ? "am" : "pm"}`;
  return withDay ? `${new Date(`${d}T00:00:00Z`).toLocaleDateString("en-IN", { day: "numeric", month: "short", timeZone: "UTC" })}, ${time}` : time;
}
/** Tomorrow at 10:00 in the studio's time zone, for date fields. */
export const tomorrow = (zone = "Asia/Kolkata") => `${new Date(Date.now() + 864e5).toLocaleDateString("en-CA", { timeZone: zone })}T10:00`;

export const seconds = (s?: number | null) => (s == null ? "" : s < 90 ? `${Math.round(s)} s` : `${Math.floor(s / 60)} min ${Math.round(s % 60)} s`);

/** Everything a person can do with one planned or failed post. */
export function PostActions({ x, onDone }: { x: any; onDone: () => void }) {
  const [move, setMove] = useState(false);
  const [at, setAt] = useState(x.local ?? tomorrow());
  const act = async (what: string, json: any = {}) => { await social(`queue/${x.id}/${what}`, json); onDone(); };
  if (!x.can_edit) return null;
  const moving = ["scheduled", "queued"].includes(x.status) && !x.started;
  return (
    <div className="scene-tools">
      {x.status === "scheduled" && <ActionButton kind="sm" confirm={`Publish "${x.title}" to ${x.account.name} now?`} onClick={() => act("publish-now")}>Publish now</ActionButton>}
      {moving && <button className="btn sm" onClick={() => setMove(true)}>Move</button>}
      {["failed", "needs_reauth"].includes(x.status) && (x.unclear
        ? <ActionButton kind="sm" confirm={`Have you looked on ${x.account.platform_label} and made sure this post isn't there? Trying again would post it a second time.`} onClick={() => act("retry", { checked: true })}>It isn’t there, try again</ActionButton>
        : <ActionButton kind="sm" onClick={() => act("retry")}>Try again</ActionButton>)}
      {x.status === "needs_reauth" && <Link className="btn sm" href="/accounts">Sign in</Link>}
      {["scheduled", "queued", "failed", "needs_reauth"].includes(x.status) && <ActionButton kind="sm ghost" confirm={x.status === "failed" ? "Remove this from the list?" : `Cancel this post to ${x.account.name}?`} onClick={() => act("cancel")}>{x.status === "failed" ? "Dismiss" : "Cancel"}</ActionButton>}
      {x.permalink && <a className="btn sm" href={x.permalink} target="_blank" rel="noreferrer">View</a>}
      {move && <Dialog title={`Move "${x.title}"`} onClose={() => setMove(false)}>
        <p className="small muted">To {x.account.name}. Time zone: {x.timezone}.</p>
        <div className="row gap"><input type="datetime-local" value={at} onChange={(e) => setAt(e.target.value)} style={{ maxWidth: 260 }} aria-label="New date and time" />
          <ActionButton kind="primary" onClick={async () => { await act("reschedule", { at }); setMove(false); }}>Save</ActionButton></div>
      </Dialog>}
    </div>
  );
}

export function PostRow({ x, onDone }: { x: any; onDone: () => void }) {
  return (
    <div className="qrow">
      {x.thumb ? <img src={x.thumb} alt="" loading="lazy" /> : <span className="nothumb"><Icon name="reel" /></span>}
      <div><Link className="t" href={x.link}>{x.title}</Link><div className="small muted">{x.format_label}</div></div>
      <Who a={x.account} sm />
      <div><Status value={x.status} /> <span className="small muted">{x.status === "queued" && x.next_attempt_at ? "tries again soon" : nice(x.local)}</span>
        {["uploading", "processing"].includes(x.status) && x.progress > 0 && x.progress < 100 && <div className="bar-track" role="progressbar" aria-valuenow={x.progress} aria-valuemin={0} aria-valuemax={100}><i style={{ width: `${x.progress}%` }} /></div>}
        {x.error && x.status !== "published" && <div className={`small ${["failed", "needs_reauth"].includes(x.status) ? "field-err" : "muted"}`}>{x.error}</div>}
        {x.note && <div className="small" style={{ color: "var(--warn)" }}>{x.note}</div>}</div>
      <PostActions x={x} onDone={onDone} />
    </div>
  );
}
