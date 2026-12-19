"use client";
import { AppMark, ErrorLine, Loading, PageHeader, StatusBadge } from "@/components/ui";
import { when } from "@/lib/api";
import { useApi } from "@/lib/hooks";

interface Probe {
  slug: string; name: string; badge: string; reachable: boolean | null; http_status?: number; latency_ms?: number;
  detail?: unknown; last_opened_at: string | null;
}
interface Health { checked_at: string; apps: Probe[]; host: unknown }

export default function SystemHealthPage() {
  const { data, error, loading, reload } = useApi<Health>("/auth/admin/health");
  return (
    <>
      <PageHeader title="System health" lead="Each application's health check, answered from inside the server."
        actions={<button type="button" className="btn-quiet" onClick={reload} disabled={loading}>{loading ? "Checking…" : "Check again"}</button>} />
      {loading && !data ? <Loading /> : <ErrorLine message={error} />}
      {data && (
        <>
          <div className="panel overflow-x-auto">
            <table className="w-full min-w-[640px]">
              <thead className="border-b border-line">
                <tr><th className="th">Application</th><th className="th">Status</th><th className="th">Health check</th><th className="th">Last opened</th></tr>
              </thead>
              <tbody className="divide-y divide-line">
                {data.apps.map((a) => (
                  <tr key={a.slug}>
                    <td className="td"><span className="flex items-center gap-3"><AppMark slug={a.slug} size={28} /><span className="font-medium text-ink">{a.name}</span></span></td>
                    <td className="td"><StatusBadge status={a.badge} /></td>
                    <td className="td text-slate">
                      {a.reachable === null ? "Not configured" : a.reachable ? `HTTP ${a.http_status} in ${a.latency_ms} ms` : `No answer (${String(a.detail)})`}
                    </td>
                    <td className="td whitespace-nowrap text-muted">{when(a.last_opened_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-4 text-sm text-muted">Checked {when(data.checked_at)}. CPU, memory and disk per container will appear here once server monitoring is switched on.</p>
        </>
      )}
    </>
  );
}
