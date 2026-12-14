import { Link } from "react-router-dom";
import { Download, Trash2 } from "lucide-react";
import { api, fmtBytes, fmtNum, fmtTime } from "../api";
import type { OutputFile } from "../types";
import { Empty, ErrorBox, Page, useLoad } from "../components/ui";

export default function Outputs() {
  const { data, error, reload } = useLoad(() => api.get<OutputFile[]>("/api/outputs"));
  return (
    <Page title="Output Management" subtitle="Every generated master and exception workbook, with download history recorded in the audit log.">
      <ErrorBox error={error} />
      <div className="card">
        {!data?.length ? <Empty>No outputs yet. Run a consolidation from Data Mapping or a template.</Empty> : (
          <table className="w-full text-sm">
            <thead className="text-left text-xs uppercase text-slate-500"><tr><th className="px-4 py-2">File</th><th>Type</th><th>Format</th><th>Rows</th><th>Size</th><th>Created</th><th /></tr></thead>
            <tbody>{data.map((o) => (
              <tr key={o.id} className="border-t border-slate-100">
                <td className="px-4 py-2.5 font-medium">{o.file_name}{o.meta?.split && <div className="text-xs text-amber-700">Split across sheets: {o.meta.master_sheets.join(", ")}</div>}</td>
                <td className="capitalize">{o.kind.replace("_", " ")}</td><td className="uppercase">{o.format}</td>
                <td className="tabular-nums">{fmtNum(o.row_count)}</td><td>{fmtBytes(o.size_bytes)}</td><td className="text-slate-500">{fmtTime(o.created_at)}</td>
                <td className="text-right pr-3 whitespace-nowrap">
                  {o.job_id && <Link to={`/jobs/${o.job_id}`} className="btn-ghost">Job</Link>}
                  <a className="btn-secondary" href={`/api/outputs/${o.id}/download`}><Download size={14} /> Download</a>
                  <button className="btn-danger" onClick={async () => { if (confirm(`Delete ${o.file_name}?`)) { await api.del(`/api/outputs/${o.id}`); reload(); } }}><Trash2 size={14} /></button>
                </td>
              </tr>))}
            </tbody>
          </table>
        )}
      </div>
    </Page>
  );
}
