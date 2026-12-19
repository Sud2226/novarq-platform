import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Search } from "lucide-react";
import { api, fmtNum } from "../api";
import type { Dataset, SheetInfo } from "../types";
import { ServerGrid } from "../components/DataGrid";
import { Empty, ErrorBox, Page, TypeChip, useLoad } from "../components/ui";

export default function Explorer() {
  const { sheetId } = useParams();
  const nav = useNavigate();
  const { data: sheets, error } = useLoad(() => api.get<SheetInfo[]>("/api/sheets"));
  const [sheet, setSheet] = useState<SheetInfo | null>(null);
  const [q, setQ] = useState("");
  const [search, setSearch] = useState("");
  const [total, setTotal] = useState<number | null>(null);
  const [tab, setTab] = useState<"data" | "profile">("data");
  const [hdr, setHdr] = useState<number | "">("");

  useEffect(() => {
    if (!sheets?.length) return;
    const s = sheets.find((x) => x.id === sheetId) ?? (sheetId ? null : sheets[0]);
    if (s && s.id !== sheetId) nav(`/explorer/${s.id}`, { replace: true });
    setSheet(s ?? null); setSearch(""); setQ(""); setTotal(null);
  }, [sheets, sheetId]); // eslint-disable-line react-hooks/exhaustive-deps

  const groups = useMemo(() => {
    const g: Record<string, SheetInfo[]> = {};
    (sheets ?? []).forEach((s) => (g[`${s.dataset_name} (v${s.dataset_version})`] ??= []).push(s));
    return g;
  }, [sheets]);

  const setHeader = async () => {
    if (!sheet || hdr === "") return;
    await api.post<{ job_id: string }>(`/api/datasets/${sheet.dataset_id}/reprocess`, { header_rows: { [sheet.name]: Number(hdr) - 1 } });
    nav("/upload");
  };

  return (
    <Page title="Data Explorer" subtitle="Browse any worksheet with server-side paging, sorting and search. Only the visible page is sent to the browser.">
      <ErrorBox error={error} />
      {sheets && !sheets.length && <Empty>No processed sheets yet. Upload files first.</Empty>}
      {sheet && (
        <>
          <div className="flex flex-wrap gap-3 items-center mb-3">
            <select className="input min-w-80" value={sheet.id} onChange={(e) => nav(`/explorer/${e.target.value}`)}>
              {Object.entries(groups).map(([g, ss]) => (
                <optgroup key={g} label={g}>{ss.map((s) => <option key={s.id} value={s.id}>{s.name} ({fmtNum(s.row_count)} rows)</option>)}</optgroup>
              ))}
            </select>
            <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); setSearch(q); }}>
              <div className="relative"><Search size={14} className="absolute left-2.5 top-2.5 text-slate-400" />
                <input className="input pl-8 w-72" placeholder="Search all columns" value={q} onChange={(e) => setQ(e.target.value)} /></div>
              <button className="btn-secondary">Search</button>
              {search && <button type="button" className="btn-ghost" onClick={() => { setQ(""); setSearch(""); }}>Clear</button>}
            </form>
            <div className="text-sm text-slate-500 ml-auto">{total != null && `${fmtNum(total)} ${search ? "matching " : ""}rows`} · {sheet.column_count} columns</div>
          </div>
          <div className="flex gap-1 mb-2">
            {(["data", "profile"] as const).map((t) => (
              <button key={t} className={`btn ${tab === t ? "bg-slate-800 text-white" : "btn-ghost"}`} onClick={() => setTab(t)}>{t === "data" ? "Data" : "Column profile"}</button>
            ))}
          </div>
          {tab === "data" ? (
            <ServerGrid sheetId={sheet.id} columns={sheet.columns} search={search} onTotal={setTotal} />
          ) : (
            <div className="card overflow-auto">
              <table className="w-full text-sm">
                <thead className="text-left text-xs uppercase text-slate-500"><tr><th className="px-4 py-2">Column</th><th>Type</th><th>Nulls</th><th>Distinct (approx.)</th><th>Examples</th></tr></thead>
                <tbody>{sheet.columns.map((c) => (
                  <tr key={c.name} className="border-t border-slate-100">
                    <td className="px-4 py-2 font-medium">{c.name}{c.original_name && c.original_name !== c.name && <div className="text-xs text-slate-400">source header: “{c.original_name}”</div>}</td>
                    <td><TypeChip t={c.logical_type} semantic={c.semantic_type} /></td>
                    <td className="tabular-nums">{fmtNum(c.null_count)}</td>
                    <td className="tabular-nums">{fmtNum(c.distinct_estimate)}</td>
                    <td className="text-slate-500 truncate max-w-md">{c.examples.join(", ")}</td>
                  </tr>))}
                </tbody>
              </table>
              <div className="p-4 border-t border-slate-100 flex items-center gap-2 text-sm">
                Header detected on sheet row <b>{sheet.header_row + 1}</b>. Wrong? Set header row:
                <input className="input w-20" type="number" min={1} value={hdr} onChange={(e) => setHdr(e.target.value ? Number(e.target.value) : "")} />
                <button className="btn-secondary" disabled={hdr === ""} onClick={setHeader}>Re-process sheet</button>
              </div>
            </div>
          )}
        </>
      )}
    </Page>
  );
}
