"use client";

import Link from "next/link";
import { useState } from "react";
import { api, useApi } from "@/lib/api";
import { ActionButton, Card, ErrorBox, PageHead } from "@/components/ui";

const DOW = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

export default function CalendarPage() {
  const now = new Date();
  const [month, setMonth] = useState(now.toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" }).slice(0, 7));
  const cal = useApi(`/api/calendar?month=${month}`);
  const slots = useApi<any[]>("/api/slots");
  const series = useApi<any[]>("/api/series");
  const accts = useApi("/api/instagram/accounts");
  const policy = useApi("/api/system/policy");
  const [y, m] = month.split("-").map(Number);
  const first = new Date(Date.UTC(y, m - 1, 1));
  const lead = (first.getUTCDay() + 6) % 7;
  const days = new Date(Date.UTC(y, m, 0)).getUTCDate();
  const cells = Array.from({ length: Math.ceil((lead + days) / 7) * 7 }, (_, i) => i - lead + 1);
  const shift = (d: number) => { const t = new Date(Date.UTC(y, m - 1 + d, 1)); setMonth(t.toISOString().slice(0, 7)); };
  const reloadAll = () => { cal.reload(); slots.reload(); policy.reload(); };
  return (
    <>
      <PageHead title="PUBLISHING CALENDAR" sub={`All times ${cal.data?.timezone ?? "Asia/Kolkata"}. Solid = scheduled/published posts, dashed = weekly slots.`}
        actions={<><button className="btn" onClick={() => shift(-1)}>←</button><b className="mono">{month}</b><button className="btn" onClick={() => shift(1)}>→</button></>} />
      <ErrorBox error={cal.error} />
      <Card>
        <div className="cal">
          {DOW.map((d) => <div key={d} className="dow">{d}</div>)}
          {cells.map((d, i) => {
            const inMonth = d >= 1 && d <= days;
            const iso = `${month}-${String(d).padStart(2, "0")}`;
            const jobs = inMonth ? (cal.data?.jobs ?? []).filter((j: any) => j.local.startsWith(iso)) : [];
            const sl = inMonth ? (cal.data?.slots ?? []).filter((s: any) => s.date === iso) : [];
            return (
              <div key={i} className={`day ${inMonth ? "" : "out"} ${iso === cal.data?.today ? "today" : ""}`}>
                <span className="n">{inMonth ? d : ""}</span>
                {jobs.map((j: any) => (
                  <Link key={j.id} href={`/reels/${j.reel_id}`} className="ev" style={{ background: j.reel?.series_color ?? "#ffc861", opacity: j.status === "cancelled" ? 0.4 : 1 }}
                    title={`${j.status} · ${j.reel?.title}`}>{j.local.slice(11)} {j.reel?.series_code} {j.status === "published" ? "✓" : j.status === "failed" ? "✗" : ""}</Link>
                ))}
                {sl.map((s: any) => <span key={s.slot_id} className="ev slot" style={{ borderColor: s.color }}>{s.time} {s.series}</span>)}
              </div>
            );
          })}
        </div>
      </Card>
      <Card title="Weekly slots" actions={
        <label className="check"><input type="checkbox" checked={!!policy.data?.auto_fill_slots} onChange={async (e) => { await api("/api/system/policy", { method: "PUT", json: { auto_fill_slots: e.target.checked } }); reloadAll(); }} />
          Auto-place <b>approved</b> reels into enabled slots</label>}>
        <p className="small muted" style={{ marginTop: 0 }}>
          Slots never approve anything. With auto-place on, the scheduler only fills a slot with a reel you already approved, within your {policy.data?.max_posts_per_day ?? "—"}-per-day limit. Each slot needs an account.
        </p>
        <table>
          <thead><tr><th>Day</th><th>Time</th><th>Series</th><th>Account</th><th>Enabled</th><th /></tr></thead>
          <tbody>
            {(slots.data ?? []).map((s) => (
              <tr key={s.id}>
                <td>{DOW[s.weekday]}</td>
                <td><input type="time" defaultValue={s.time_local} onBlur={async (e) => { if (e.target.value !== s.time_local) { await api(`/api/slots/${s.id}`, { method: "PATCH", json: { time_local: e.target.value } }); reloadAll(); } }} style={{ width: 120 }} /></td>
                <td><select value={s.series_id ?? ""} onChange={async (e) => { await api(`/api/slots/${s.id}`, { method: "PATCH", json: { series_id: e.target.value ? Number(e.target.value) : null } }); reloadAll(); }}>
                  <option value="">Any series</option>{(series.data ?? []).map((x) => <option key={x.id} value={x.id}>{x.title}</option>)}</select></td>
                <td><select value={s.account_id ?? ""} onChange={async (e) => { await api(`/api/slots/${s.id}`, { method: "PATCH", json: { account_id: e.target.value ? Number(e.target.value) : null } }); reloadAll(); }}>
                  <option value="">—</option>{(accts.data?.accounts ?? []).filter((a: any) => a.active).map((a: any) => <option key={a.id} value={a.id}>@{a.username}</option>)}</select></td>
                <td><input type="checkbox" checked={s.enabled} onChange={async (e) => { await api(`/api/slots/${s.id}`, { method: "PATCH", json: { enabled: e.target.checked } }); reloadAll(); }} /></td>
                <td><ActionButton kind="sm ghost" onClick={async () => { await api(`/api/slots/${s.id}`, { method: "DELETE" }); reloadAll(); }}>Remove</ActionButton></td>
              </tr>
            ))}
          </tbody>
        </table>
        <div style={{ marginTop: 10 }}>
          <ActionButton kind="sm" onClick={async () => { await api("/api/slots", { method: "POST", json: { weekday: 0, time_local: "19:30", enabled: false } }); reloadAll(); }}>+ Add slot</ActionButton>
        </div>
      </Card>
    </>
  );
}
