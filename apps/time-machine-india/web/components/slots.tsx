"use client";

import { api, useApi } from "@/lib/api";
import { ActionButton, Card } from "@/components/ui";

const DOW = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

/** Weekly slots of the nostalgia series, unchanged from the old calendar. */
export default function Slots({ onChange }: { onChange: () => void }) {
  const slots = useApi<any[]>("/api/slots");
  const series = useApi<any[]>("/api/series");
  const accts = useApi("/api/instagram/accounts");
  const policy = useApi("/api/system/policy");
  const reloadAll = () => { onChange(); slots.reload(); policy.reload(); };
  return (
      <Card title="Weekly slots for the nostalgia series" actions={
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
  );
}
