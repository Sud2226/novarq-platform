"use client";
import { useState } from "react";
import { ErrorLine, Loading, PageHeader } from "@/components/ui";
import { useApi } from "@/lib/hooks";
import type { AuditEntry } from "@/lib/types";

const FILTERS = [
  { value: "", label: "Everything" },
  { value: "login", label: "Sign-ins" },
  { value: "user", label: "User changes" },
  { value: "grants", label: "Access changes" },
  { value: "app", label: "Application settings" },
  { value: "password", label: "Password changes" },
];

export default function AuditLogsPage() {
  const [action, setAction] = useState("");
  const { data, error, loading } = useApi<AuditEntry[]>(`/auth/admin/audit?limit=300${action ? `&action=${action}` : ""}`);
  return (
    <>
      <PageHeader title="Audit logs" lead="Every sign-in and every change to users, access and applications. Entries can't be edited or deleted." />
      <div className="mb-4 flex items-center gap-3">
        <label htmlFor="filter" className="text-sm text-muted">Show</label>
        <select id="filter" className="field w-auto py-1.5" value={action} onChange={(e) => setAction(e.target.value)}>
          {FILTERS.map((f) => <option key={f.value} value={f.value}>{f.label}</option>)}
        </select>
      </div>
      {loading && !data ? <Loading /> : <ErrorLine message={error} />}
      {data && (
        <div className="panel overflow-x-auto">
          <table className="w-full min-w-[760px]">
            <thead className="border-b border-line">
              <tr><th className="th">When</th><th className="th">Who</th><th className="th">Action</th><th className="th">Details</th><th className="th">From</th></tr>
            </thead>
            <tbody className="divide-y divide-line">
              {data.map((e) => (
                <tr key={e.id}>
                  <td className="td whitespace-nowrap text-muted">{new Date(e.at).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })}</td>
                  <td className="td text-ink">{e.actor || "–"}</td>
                  <td className="td text-ink">{e.action}</td>
                  <td className="td max-w-sm break-words text-xs text-muted">{Object.keys(e.detail ?? {}).length ? JSON.stringify(e.detail) : ""}</td>
                  <td className="td text-muted">{e.ip || "–"}</td>
                </tr>
              ))}
              {data.length === 0 && <tr><td className="td text-muted" colSpan={5}>No entries.</td></tr>}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
