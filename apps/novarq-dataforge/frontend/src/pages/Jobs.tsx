import { Link, useNavigate, useParams } from "react-router-dom";
import { Download, RotateCcw, Square } from "lucide-react";
import { api, fmtBytes, fmtNum, fmtTime } from "../api";
import type { Job, OutputFile } from "../types";
import { Empty, ErrorBox, Page, Progress, StatusBadge, Warn, usePoll, useLoad } from "../components/ui";

const active = (s: string) => s === "queued" || s === "running";

export default function Jobs() {
  const { jobId } = useParams();
  const nav = useNavigate();
  const list = useLoad(() => api.get<Job[]>("/api/jobs"));
  usePoll(list.reload, 2000, (list.data ?? []).some((j) => active(j.status)));
  return (
    <Page title="Processing Jobs" subtitle="Background ingestion and consolidation jobs. Jobs persist across restarts and resume from their last committed stage.">
      <ErrorBox error={list.error} />
      <div className="grid xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] gap-4">
        <div className="card overflow-hidden">
          {!list.data?.length ? <Empty>No jobs yet.</Empty> : (
            <table className="w-full text-sm">
              <thead className="text-left text-xs uppercase text-slate-500"><tr><th className="px-4 py-2">Job</th><th>Status</th><th className="w-40">Progress</th><th>Created</th></tr></thead>
              <tbody>{list.data.map((j) => (
                <tr key={j.id} onClick={() => nav(`/jobs/${j.id}`)} className={`border-t border-slate-100 cursor-pointer hover:bg-slate-50 ${j.id === jobId ? "bg-blue-50/60" : ""}`}>
                  <td className="px-4 py-2"><div className="font-medium capitalize">{j.kind}</div><div className="text-xs text-slate-500 truncate max-w-64">{j.kind === "ingest" ? "file ingestion" : j.name}</div></td>
                  <td><StatusBadge status={j.status} /></td>
                  <td className="pr-4"><Progress value={j.progress} /><div className="text-xs text-slate-500 truncate max-w-40">{j.message}</div></td>
                  <td className="text-slate-500 text-xs">{fmtTime(j.created_at)}</td>
                </tr>))}
              </tbody>
            </table>
          )}
        </div>
        <div>{jobId ? <JobDetail id={jobId} onChange={list.reload} /> : <div className="card"><Empty>Select a job to see its statistics, logs and outputs.</Empty></div>}</div>
      </div>
    </Page>
  );
}

function JobDetail({ id, onChange }: { id: string; onChange: () => void }) {
  const { data: j, error, reload } = useLoad(() => api.get<Job>(`/api/jobs/${id}`), [id]);
  const outs = useLoad(() => api.get<OutputFile[]>(`/api/outputs?job_id=${id}`), [id, j?.status]);
  usePoll(() => { reload(); onChange(); }, 1500, !!j && active(j.status));
  if (error) return <ErrorBox error={error} />;
  if (!j) return null;
  const st = j.result?.stats;
  const doAct = async (a: string) => { await api.post(`/api/jobs/${id}/${a}`); reload(); onChange(); };
  return (
    <div className="card p-4 space-y-4">
      <div className="flex items-center gap-3">
        <div className="font-semibold capitalize">{j.kind}</div><StatusBadge status={j.status} />
        <div className="text-xs text-slate-500">attempt {j.attempts} · {j.id.slice(0, 8)}</div>
        <div className="ml-auto flex gap-2">
          {active(j.status) && <button className="btn-secondary" onClick={() => doAct("cancel")}><Square size={13} /> Cancel</button>}
          {(j.status === "failed" || j.status === "cancelled") && <button className="btn-primary" onClick={() => doAct("retry")}><RotateCcw size={13} /> Retry from checkpoint</button>}
        </div>
      </div>
      {active(j.status) && <Progress value={j.progress} />}
      {j.error && <ErrorBox error={j.error} />}
      {j.checkpoint_stages.length > 0 && <div className="text-xs text-slate-500">Committed stages: {j.checkpoint_stages.join(", ")}</div>}
      {j.result?.warnings?.map((w: string) => <Warn key={w}>{w}</Warn>)}

      {(outs.data ?? []).length > 0 && (
        <div>
          <div className="label mb-1">Outputs</div>
          {outs.data!.map((o) => (
            <a key={o.id} href={`/api/outputs/${o.id}/download`} className="flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 hover:bg-slate-50 mb-1.5">
              <Download size={15} className="text-accent" /><span className="font-medium">{o.file_name}</span>
              <span className="text-xs text-slate-500 ml-auto">{fmtNum(o.row_count)} rows · {fmtBytes(o.size_bytes)}{o.meta?.split ? " · split across sheets" : ""}</span>
            </a>
          ))}
        </div>
      )}

      {st && (
        <div className="space-y-3">
          <div className="grid grid-cols-3 gap-2 text-sm">
            <div className="rounded-lg bg-slate-50 p-2"><div className="label">Master rows</div><b className="tabular-nums">{fmtNum(st.master_rows)}</b></div>
            <div className="rounded-lg bg-slate-50 p-2"><div className="label">Columns</div><b>{st.master_columns}</b></div>
            <div className="rounded-lg bg-slate-50 p-2"><div className="label">Duration</div><b>{st.elapsed_seconds}s</b></div>
          </div>
          <div>
            <div className="label mb-1">Sources</div>
            <table className="w-full text-sm"><tbody>{Object.entries<any>(st.sources).map(([a, s]) => (
              <tr key={a} className="border-t border-slate-100"><td className="py-1 font-mono text-xs">{a}</td><td className="text-slate-600">{s.file} › {s.sheet}</td><td className="text-right tabular-nums">{fmtNum(s.rows)} rows</td></tr>
            ))}</tbody></table>
          </div>
          <div>
            <div className="label mb-1">Steps</div>
            {(st.steps ?? []).map((s: any, i: number) => (
              <div key={i} className="rounded-lg border border-slate-200 p-2.5 mb-2 text-sm">
                {s.type === "join" ? (<>
                  <div className="font-medium">{s.how.toUpperCase()} JOIN <span className="font-mono">{s.source}</span> on {s.keys.join(", ")} <span className="text-xs text-slate-500">({s.match_mode}, {s.cardinality}{s.cardinality_ok ? "" : " – violated"})</span></div>
                  <div className="grid grid-cols-2 gap-x-4 text-xs text-slate-600 mt-1">
                    <div>Left matched: <b>{fmtNum(s.left_matched_rows)}</b> / {fmtNum(s.left_rows)}</div>
                    <div>Right matched: <b>{fmtNum(s.right_matched_rows)}</b> / {fmtNum(s.right_rows)}</div>
                    <div className={s.left_unmatched_rows ? "text-amber-700" : ""}>Left unmatched: {fmtNum(s.left_unmatched_rows)}</div>
                    <div className={s.right_unmatched_rows ? "text-amber-700" : ""}>Right unmatched: {fmtNum(s.right_unmatched_rows)}</div>
                    <div>Left duplicate keys: {fmtNum(s.left_duplicate_keys)}</div><div>Right duplicate keys: {fmtNum(s.right_duplicate_keys)}</div>
                  </div>
                </>) : (
                  <div><b>APPEND</b> <span className="font-mono">{s.source}</span>: {fmtNum(s.left_rows)} + {fmtNum(s.right_rows)} rows
                    {s.columns_only_in_source?.length > 0 && <div className="text-xs text-slate-500">New columns: {s.columns_only_in_source.join(", ")}</div>}</div>
                )}
              </div>
            ))}
          </div>
          {Object.keys(st.exception_rows ?? {}).length > 0 && (
            <div><div className="label mb-1">Exception sets (sheets in the output workbook)</div>
              {Object.entries<number>(st.exception_rows).map(([k, v]) => <div key={k} className="flex text-sm border-t border-slate-100 py-1"><span>{k}</span><span className="ml-auto tabular-nums">{fmtNum(v)}</span></div>)}
            </div>
          )}
        </div>
      )}
      {j.kind === "ingest" && j.result?.sheets && (
        <div className="text-sm">{j.result.sheets.map((s: any) => <div key={s.name}>{s.name}: {fmtNum(s.rows)} rows × {s.columns} columns</div>)}
          <Link to="/explorer" className="text-accent text-sm">Open in Data Explorer →</Link></div>
      )}
      <details>
        <summary className="label cursor-pointer">Processing log ({j.logs?.length ?? 0})</summary>
        <div className="mt-2 font-mono text-xs bg-slate-900 text-slate-200 rounded-lg p-3 max-h-72 overflow-auto">
          {(j.logs ?? []).map((l, i) => <div key={i}><span className="text-slate-500">{l.t.slice(11, 19)}</span> {l.msg}{l.trace && <pre className="text-red-300 whitespace-pre-wrap">{l.trace}</pre>}</div>)}
        </div>
      </details>
    </div>
  );
}
