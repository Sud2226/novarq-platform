import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, fmtNum } from "../api";
import { ErrorBox, Kpi, Page, useLoad } from "../components/ui";

interface Dash {
  total_files: number; total_records: number; records_processed: number; consolidation_runs: number; matched_records: number;
  unmatched_records: number; duplicate_records: number; match_rate: number | null; templates: number; avg_seconds: number | null;
  job_status: Record<string, number>; trend: { day: string; runs: number; rows: number; seconds: number }[]; source_volume: { name: string; rows: number }[];
}
const INK = "#2563eb";
const axis = { fontSize: 11, fill: "#64748b" };

export default function Dashboard() {
  const { data: d, error } = useLoad(() => api.get<Dash>("/api/dashboard"));
  return (
    <Page title="Dashboard" subtitle="Live figures computed from stored files and completed processing runs">
      <ErrorBox error={error} />
      {d && (
        <>
          <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-6 gap-3">
            <Kpi label="Source files" value={fmtNum(d.total_files)} />
            <Kpi label="Records received" value={fmtNum(d.total_records)} />
            <Kpi label="Records processed" value={fmtNum(d.records_processed)} hint={`${d.consolidation_runs} consolidation runs`} />
            <Kpi label="Join match rate" value={d.match_rate == null ? "–" : `${d.match_rate}%`} hint={`${fmtNum(d.matched_records)} matched`} />
            <Kpi label="Unmatched records" value={fmtNum(d.unmatched_records)} hint="across all join steps" />
            <Kpi label="Duplicate records" value={fmtNum(d.duplicate_records)} hint={d.avg_seconds != null ? `avg run ${d.avg_seconds}s` : undefined} />
          </div>
          {d.total_files === 0 && (
            <div className="card p-6 mt-4 text-sm">
              Nothing here yet. Start at <Link className="text-accent underline" to="/upload">File Upload</Link>, then build a master in <Link className="text-accent underline" to="/mapping">Data Mapping</Link>.
            </div>
          )}
          <div className="grid lg:grid-cols-2 gap-4 mt-4">
            <div className="card p-4">
              <div className="font-medium mb-3">Source-wise data volume (rows)</div>
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={d.source_volume} layout="vertical" margin={{ left: 20, right: 16 }}>
                  <CartesianGrid horizontal={false} stroke="#eef2f7" />
                  <XAxis type="number" tick={axis} tickFormatter={(v) => fmtNum(v)} />
                  <YAxis type="category" dataKey="name" width={160} tick={axis} />
                  <Tooltip formatter={(v) => fmtNum(Number(v))} cursor={{ fill: "#f1f5f9" }} />
                  <Bar dataKey="rows" name="Rows" fill={INK} radius={[0, 4, 4, 0]} barSize={14} />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <div className="card p-4">
              <div className="font-medium mb-3">Daily processing trend (rows written to masters)</div>
              <ResponsiveContainer width="100%" height={260}>
                <LineChart data={d.trend} margin={{ left: 10, right: 16 }}>
                  <CartesianGrid vertical={false} stroke="#eef2f7" />
                  <XAxis dataKey="day" tick={axis} />
                  <YAxis tick={axis} tickFormatter={(v) => fmtNum(v)} domain={[0, (m: number) => Math.ceil(m * 1.15)]} />
                  <Tooltip formatter={(v) => fmtNum(Number(v))} />
                  <Line dataKey="rows" name="Rows" stroke={INK} strokeWidth={2} dot={{ r: 4 }} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
          <div className="card p-4 mt-4">
            <div className="font-medium mb-2">Processing jobs by status</div>
            <div className="flex gap-6 text-sm">
              {Object.entries(d.job_status).map(([k, v]) => <div key={k}><span className="text-slate-500 capitalize">{k}</span> <b className="tabular-nums">{v}</b></div>)}
              <Link to="/jobs" className="text-accent ml-auto">Open Processing Jobs →</Link>
            </div>
          </div>
          <p className="text-xs text-slate-400 mt-4">Validation-quality metrics (data quality %, error-category distribution) arrive with the validation engine in Phase 4.</p>
        </>
      )}
    </Page>
  );
}
