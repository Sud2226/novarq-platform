import { api, fmtTime } from "../api";
import { Empty, ErrorBox, Page, useLoad } from "../components/ui";

interface A { id: number; action: string; entity_type: string; entity_id: string; user_id: string | null; details: any; created_at: string }

export default function Audit() {
  const { data, error } = useLoad(() => api.get<A[]>("/api/audit"));
  return (
    <Page title="Audit Logs" subtitle="Append-only record of uploads, template changes, runs, downloads and deletions.">
      <ErrorBox error={error} />
      <div className="card">
        {!data?.length ? <Empty>No activity yet.</Empty> : (
          <table className="w-full text-sm">
            <thead className="text-left text-xs uppercase text-slate-500"><tr><th className="px-4 py-2">Time</th><th>Action</th><th>Entity</th><th>User</th><th>Details</th></tr></thead>
            <tbody>{data.map((a) => (
              <tr key={a.id} className="border-t border-slate-100 align-top">
                <td className="px-4 py-2 whitespace-nowrap text-slate-500">{fmtTime(a.created_at)}</td>
                <td className="font-mono text-xs py-2">{a.action}</td>
                <td className="text-xs py-2">{a.entity_type} <span className="text-slate-400">{a.entity_id?.slice(0, 8)}</span></td>
                <td className="text-xs py-2">{a.user_id ?? "local admin"}</td>
                <td className="font-mono text-xs text-slate-600 py-2 break-all">{JSON.stringify(a.details)}</td>
              </tr>))}
            </tbody>
          </table>
        )}
      </div>
    </Page>
  );
}
