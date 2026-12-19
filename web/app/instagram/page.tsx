"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, fmtDate, fmtNum, useApi } from "@/lib/api";
import { ActionButton, Badge, Card, Empty, ErrorBox, PageHead } from "@/components/ui";

export default function InstagramPage() {
  const accts = useApi("/api/instagram/accounts");
  const jobs = useApi<any[]>("/api/publish-jobs", { poll: 10000 });
  const [flash, setFlash] = useState<{ tone: string; msg: string } | null>(null);
  const [limits, setLimits] = useState<Record<number, any>>({});
  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    if (q.get("connected")) setFlash({ tone: "good", msg: `Connected @${q.get("connected")}` });
    if (q.get("error")) setFlash({ tone: "bad", msg: q.get("error")! });
  }, []);
  const d = accts.data;
  return (
    <>
      <PageHead title="INSTAGRAM" sub="Official Instagram API with Instagram Login. The studio stores an encrypted access token, never your password." />
      <ErrorBox error={accts.error || jobs.error} />
      {flash && <div className={`alert ${flash.tone}`}>{flash.msg}</div>}
      <Card title="Accounts" actions={d?.configured ? <ActionButton kind="primary" onClick={async () => { const r = await api("/api/instagram/connect"); window.location.href = r.url; }}>Connect professional account</ActionButton> : null}>
        {!d?.configured && (
          <div className="alert warn">
            Not configured. Create a Meta app with the <b>Instagram API with Instagram Login</b> product, then set <span className="mono">INSTAGRAM_APP_ID</span>, <span className="mono">INSTAGRAM_APP_SECRET</span> and <span className="mono">APP_SECRET_KEY</span> on the API server.
            Add this OAuth redirect URI in the Meta app: <span className="mono">{d?.redirect_uri}</span>. Scopes requested: <span className="mono">{d?.scopes?.join(", ")}</span>.
          </div>
        )}
        {!d?.accounts?.length ? <Empty>No accounts connected.</Empty> : (
          <table><thead><tr><th>Account</th><th>Type</th><th>Followers</th><th>Token expires</th><th>Publishing quota (24h)</th><th /></tr></thead><tbody>
            {d.accounts.map((a: any) => (
              <tr key={a.id}>
                <td><b>@{a.username}</b> {!a.active && <Badge value="disconnected" tone="muted" />}<div className="mono muted small">{a.ig_user_id}</div></td>
                <td>{a.account_type}</td><td>{fmtNum(a.followers_count)}</td><td>{fmtDate(a.token_expires_at, false)}</td>
                <td>{limits[a.id] ? `${limits[a.id].quota_usage ?? "?"} / ${limits[a.id].quota_total ?? "?"}` : a.active ? <ActionButton kind="sm" onClick={async () => setLimits({ ...limits, [a.id]: await api(`/api/instagram/accounts/${a.id}/limit`) })}>Check live quota</ActionButton> : "—"}</td>
                <td>{a.active && <ActionButton kind="sm danger" confirm={`Disconnect @${a.username}? Scheduled posts for it will be cancelled.`} onClick={async () => { await api(`/api/instagram/accounts/${a.id}`, { method: "DELETE" }); accts.reload(); jobs.reload(); }}>Disconnect</ActionButton>}</td>
              </tr>
            ))}
          </tbody></table>
        )}
      </Card>
      <Card title="Publishing history">
        {!jobs.data?.length ? <Empty>No publishing jobs yet.</Empty> : (
          <table><thead><tr><th>Job</th><th>Reel</th><th>Scheduled (IST)</th><th>Status</th><th>Result / error</th><th /></tr></thead><tbody>
            {jobs.data.map((p) => (
              <tr key={p.id}>
                <td className="mono">#{p.id}</td>
                <td><Link href={`/reels/${p.reel_id}`}>{p.reel?.title}</Link><div className="muted small">{p.reel?.series_code}</div></td>
                <td>{fmtDate(p.scheduled_at)}</td>
                <td><Badge value={p.status} /><div className="muted small">{p.attempts} attempt(s){p.next_attempt_at && p.status === "retry_wait" ? ` · next ${fmtDate(p.next_attempt_at)}` : ""}</div></td>
                <td className="small">{p.permalink ? <a href={p.permalink} target="_blank" rel="noreferrer">{p.permalink}</a> : <span style={{ color: p.last_error ? "var(--bad)" : undefined }}>{p.last_error || "—"}</span>}
                  {p.history?.length > 0 && <details><summary className="muted">history</summary>{p.history.map((h: any, i: number) => <div key={i} className="mono muted">{fmtDate(h.t)} {h.event} {h.detail}</div>)}</details>}</td>
                <td className="row gap">
                  {["failed", "retry_wait"].includes(p.status) && <ActionButton kind="sm" confirm="Retry publishing this approved reel now?" onClick={async () => { await api(`/api/publish-jobs/${p.id}/retry`, { method: "POST" }); jobs.reload(); }}>Retry</ActionButton>}
                  {["scheduled", "retry_wait", "failed"].includes(p.status) && <ActionButton kind="sm ghost" onClick={async () => { await api(`/api/publish-jobs/${p.id}/cancel`, { method: "POST" }); jobs.reload(); }}>Cancel</ActionButton>}
                </td>
              </tr>
            ))}
          </tbody></table>
        )}
      </Card>
    </>
  );
}
