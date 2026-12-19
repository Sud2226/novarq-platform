import { useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Copy, Download, Pencil, Play, Plus, Trash2, Upload } from "lucide-react";
import { api, fmtTime } from "../api";
import type { Template } from "../types";
import { Empty, ErrorBox, Page, useLoad } from "../components/ui";

export default function Templates() {
  const { data, error, reload } = useLoad(() => api.get<Template[]>("/api/templates"));
  const [msg, setMsg] = useState<string | null>(null);
  const nav = useNavigate();
  const file = useRef<HTMLInputElement>(null);
  const act = (p: Promise<any>) => p.then(reload).catch((e) => setMsg(e.message));
  const run = async (t: Template) => {
    try { const r = await api.post<{ job_id: string }>("/api/consolidation/run", { template_id: t.id }); nav(`/jobs/${r.job_id}`); }
    catch (e: any) { setMsg(e.message); }
  };
  return (
    <Page title="Master Templates" subtitle="Reusable consolidation configurations: sources, relationships, output structure, naming and format. Every save creates a new version."
      actions={<>
        <button className="btn-secondary" onClick={() => file.current?.click()}><Upload size={14} /> Import</button>
        <input ref={file} type="file" accept=".json" className="hidden" onChange={(e) => {
          const f = e.target.files?.[0]; if (f) act(api.upload("/api/templates/import", [f], "file")); e.target.value = "";
        }} />
        <Link to="/mapping" className="btn-primary"><Plus size={14} /> New template</Link>
      </>}>
      <ErrorBox error={msg || error} />
      <div className="card">
        {!data?.length ? <Empty>No templates yet. Build one in Data Mapping and save it.</Empty> : (
          <table className="w-full text-sm">
            <thead className="text-left text-xs uppercase text-slate-500"><tr><th className="px-4 py-2">Name</th><th>Version</th><th>Sources</th><th>Output</th><th>File name pattern</th><th>Updated</th><th /></tr></thead>
            <tbody>{data.map((t) => (
              <tr key={t.id} className="border-t border-slate-100">
                <td className="px-4 py-2.5"><div className="font-medium">{t.name}</div><div className="text-xs text-slate-500">{t.description}</div></td>
                <td>v{t.version}</td>
                <td>{t.config.sources.map((s) => s.alias).join(", ")}</td>
                <td className="uppercase">{t.output_format}</td>
                <td className="font-mono text-xs">{t.file_name_pattern}</td>
                <td className="text-slate-500">{fmtTime(t.updated_at)}</td>
                <td className="text-right pr-3 whitespace-nowrap">
                  <button className="btn-ghost" title="Run" onClick={() => run(t)}><Play size={14} /></button>
                  <Link className="btn-ghost" title="Edit" to={`/mapping/${t.id}`}><Pencil size={14} /></Link>
                  <button className="btn-ghost" title="Duplicate" onClick={() => act(api.post(`/api/templates/${t.id}/duplicate`))}><Copy size={14} /></button>
                  <a className="btn-ghost" title="Export JSON" href={`/api/templates/${t.id}/export`}><Download size={14} /></a>
                  <button className="btn-danger" title="Delete" onClick={() => confirm(`Delete template ${t.name}?`) && act(api.del(`/api/templates/${t.id}`))}><Trash2 size={14} /></button>
                </td>
              </tr>))}
            </tbody>
          </table>
        )}
      </div>
      <p className="text-xs text-slate-400 mt-3">Phase 2 adds per-column definitions (types, formats, mandatory, ranges), automatic structure detection and mapping suggestions for new files, and an approval step before changed mappings are applied.</p>
    </Page>
  );
}
