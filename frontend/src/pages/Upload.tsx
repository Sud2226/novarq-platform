import { useCallback, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { FileSpreadsheet, RefreshCw, Trash2, UploadCloud } from "lucide-react";
import { api, fmtBytes, fmtNum, fmtTime } from "../api";
import type { Dataset } from "../types";
import { Empty, ErrorBox, Page, Progress, StatusBadge, usePoll, useLoad } from "../components/ui";

const ACCEPT = ".xlsx,.xlsm,.xls,.xlsb,.ods,.csv,.tsv,.txt,.json,.jsonl,.ndjson,.xml,.zip";

export default function UploadPage() {
  const { data, error, reload } = useLoad(() => api.get<Dataset[]>("/api/datasets"));
  const [drag, setDrag] = useState(false);
  const [progress, setProgress] = useState<number | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [rejected, setRejected] = useState<{ file: string; error: string }[]>([]);
  const input = useRef<HTMLInputElement>(null);
  const busy = (data ?? []).some((d) => d.status === "pending" || d.status === "processing");
  usePoll(reload, 1500, busy);

  const send = useCallback(async (files: File[]) => {
    if (!files.length) return;
    setMsg(null); setRejected([]); setProgress(0);
    try {
      const r = await api.upload<{ datasets: Dataset[]; errors: { file: string; error: string }[] }>("/api/datasets/upload", files, "files", setProgress);
      setRejected(r.errors);
      reload();
    } catch (e: any) { setMsg(e.message); } finally { setProgress(null); }
  }, [reload]);

  const remove = async (d: Dataset) => {
    if (!confirm(`Delete ${d.name} and its processed data? This cannot be undone.`)) return;
    await api.del(`/api/datasets/${d.id}`).catch((e) => setMsg(e.message));
    reload();
  };
  const reprocess = async (d: Dataset) => { await api.post(`/api/datasets/${d.id}/reprocess`, {}); reload(); };

  const top = (data ?? []).filter((d) => !d.parent_id);
  const children = (id: string) => (data ?? []).filter((d) => d.parent_id === id);

  return (
    <Page title="File Upload" subtitle="Excel (.xlsx .xls .xlsb .ods), CSV/TSV/TXT, JSON, XML and ZIP bundles. Every worksheet is detected and converted to columnar storage.">
      <div
        onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); send(Array.from(e.dataTransfer.files)); }}
        onClick={() => input.current?.click()}
        className={`card border-2 border-dashed cursor-pointer flex flex-col items-center justify-center py-12 transition ${drag ? "border-accent bg-blue-50" : "border-slate-300 hover:border-slate-400"}`}>
        <UploadCloud size={40} className="text-accent" />
        <div className="mt-2 font-medium">Drop files here or click to browse</div>
        <div className="text-xs text-slate-500 mt-1">Multiple files at once. Re-uploads of the same file name are tracked as new versions. PDF extraction arrives in Phase 6.</div>
        <input ref={input} type="file" multiple accept={ACCEPT} className="hidden" onChange={(e) => { send(Array.from(e.target.files ?? [])); e.target.value = ""; }} />
        {progress != null && <div className="w-80 mt-4"><Progress value={progress} /><div className="text-xs text-center mt-1">Uploading {Math.round(progress * 100)}%</div></div>}
      </div>
      <ErrorBox error={msg || error} />
      {rejected.map((r) => <ErrorBox key={r.file} error={`${r.file}: ${r.error}`} />)}

      <div className="card mt-5">
        <div className="px-4 py-3 border-b border-slate-200 flex items-center">
          <div className="font-medium">Uploaded files</div>
          <button className="btn-ghost ml-auto" onClick={reload}><RefreshCw size={14} /> Refresh</button>
        </div>
        {!top.length ? <Empty>No files yet.</Empty> : (
          <table className="w-full text-sm">
            <thead className="text-left text-slate-500 text-xs uppercase">
              <tr><th className="px-4 py-2">File</th><th>Version</th><th>Size</th><th>Status</th><th>Sheets / rows</th><th>Uploaded</th><th></th></tr>
            </thead>
            <tbody>
              {top.flatMap((d) => [d, ...children(d.id)]).map((d) => (
                <tr key={d.id} className="border-t border-slate-100 align-top">
                  <td className={`px-4 py-2.5 ${d.parent_id ? "pl-10" : ""}`}>
                    <div className="flex items-center gap-2 font-medium"><FileSpreadsheet size={15} className="text-emerald-600" />{d.name}</div>
                    {d.parent_id && <div className="text-xs text-slate-400">from ZIP</div>}
                    {d.error && <div className="text-xs text-red-600 mt-1 max-w-md">{d.error}</div>}
                  </td>
                  <td className="py-2.5">v{d.version}</td>
                  <td className="py-2.5">{fmtBytes(d.size_bytes)}</td>
                  <td className="py-2.5"><StatusBadge status={d.status} /></td>
                  <td className="py-2.5">
                    {d.sheets.map((s) => (
                      <div key={s.id}><Link to={`/explorer/${s.id}`} className="text-accent hover:underline">{s.name}</Link>
                        <span className="text-slate-500"> · {fmtNum(s.row_count)} rows × {s.column_count} cols{s.header_row ? ` · header on row ${s.header_row + 1}` : ""}</span></div>
                    ))}
                  </td>
                  <td className="py-2.5 text-slate-500">{fmtTime(d.created_at)}</td>
                  <td className="py-2.5 pr-3 whitespace-nowrap text-right">
                    {d.file_type !== "zip" && <button className="btn-ghost" title="Re-run ingestion" onClick={() => reprocess(d)}><RefreshCw size={14} /></button>}
                    <button className="btn-danger" title="Delete" onClick={() => remove(d)}><Trash2 size={14} /></button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </Page>
  );
}
