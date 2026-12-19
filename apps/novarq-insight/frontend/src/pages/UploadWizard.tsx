import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, FileSpreadsheet, GitMerge, LayoutDashboard, Plus, RefreshCcw, Replace, UploadCloud } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Badge, Button, ErrorBox, Field, Input, Modal, QualityPill, Select, cn, useToast } from "../components/ui";
import { api, uploadFile } from "../lib/api";
import { bytes, fmtCell } from "../lib/format";
import type { ChangeSummary, Column, Dashboard, Dataset, UploadResult, UploadSheet } from "../lib/types";

export const TYPE_TONE: Record<string, "blue" | "green" | "amber" | "violet" | "slate"> = {
  date: "violet", currency: "green", numeric: "blue", categorical: "amber", identifier: "slate", text: "slate", boolean: "slate",
};

type Mode = "append" | "merge" | "replace";
const MODES: { key: Mode; label: string; icon: typeof Plus; text: string }[] = [
  { key: "merge", label: "Merge (upsert)", icon: GitMerge, text: "Match records by primary key: add new ones, update changed ones, keep everything else." },
  { key: "append", label: "Append", icon: Plus, text: "Add the file's rows to the end. Rows that already exist are skipped as duplicates." },
  { key: "replace", label: "Replace", icon: Replace, text: "The file becomes the full dataset. Removed records are reported; old versions stay in history." },
];

export function UploadWizard({ open, onClose, targetDataset }: { open: boolean; onClose: () => void; targetDataset?: string }) {
  const [queue, setQueue] = useState<File[]>([]);
  const [progress, setProgress] = useState(0);
  const [analysis, setAnalysis] = useState<UploadResult | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [result, setResult] = useState<{ dataset: Dataset; version: { version: number; change_summary: ChangeSummary } } | null>(null);
  const [busy, setBusy] = useState(false);

  const reset = () => {
    setQueue([]);
    setAnalysis(null);
    setError(null);
    setResult(null);
    setProgress(0);
  };
  const close = () => {
    reset();
    onClose();
  };

  const start = async (files: File[]) => {
    if (!files.length) return;
    setQueue(files);
    await analyse(files[0]);
  };
  const analyse = async (f: File) => {
    setBusy(true);
    setError(null);
    setResult(null);
    setAnalysis(null);
    setProgress(0);
    try {
      setAnalysis(await uploadFile<UploadResult>("/api/uploads", f, setProgress));
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };
  const next = () => {
    const rest = queue.slice(1);
    setQueue(rest);
    if (rest.length) analyse(rest[0]);
    else close();
  };

  return (
    <Modal open={open} onClose={close} title={analysis ? `Import ${analysis.filename}` : "Upload data"} wide="xl">
      {queue.length > 1 && (
        <div className="mb-3 text-xs text-slate-500">
          File 1 of {queue.length} in this batch · next: {queue.slice(1).map((f) => f.name).join(", ")}
        </div>
      )}
      {!analysis && !busy && !error && <DropZone onFiles={start} />}
      {busy && !analysis && (
        <div className="py-12 text-center">
          <div className="mx-auto mb-3 h-2 w-64 overflow-hidden rounded-full bg-slate-100">
            <div className="h-full bg-brand-600 transition-all" style={{ width: `${progress}%` }} />
          </div>
          <div className="text-sm text-slate-600">{progress < 100 ? `Uploading ${queue[0]?.name}… ${progress}%` : "Analysing file: detecting sheets, headers, types and data quality…"}</div>
        </div>
      )}
      {!!error && (
        <div className="space-y-3">
          <ErrorBox error={error} />
          <Button variant="secondary" onClick={reset}>Try another file</Button>
        </div>
      )}
      {analysis && !result && <Configure analysis={analysis} targetDataset={targetDataset} onDone={setResult} />}
      {result && <Summary result={result} hasNext={queue.length > 1} onNext={next} onClose={close} />}
    </Modal>
  );
}

function DropZone({ onFiles }: { onFiles: (f: File[]) => void }) {
  const [over, setOver] = useState(false);
  return (
    <label
      onDragOver={(e) => { e.preventDefault(); setOver(true); }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); onFiles([...e.dataTransfer.files]); }}
      className={cn("flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-14 text-center transition", over ? "border-brand-500 bg-brand-50" : "border-slate-300 hover:border-brand-400 hover:bg-slate-50")}
    >
      <UploadCloud className="mb-3 size-10 text-brand-600" />
      <div className="font-semibold text-navy-900">Drop Excel or CSV files here</div>
      <div className="mt-1 text-sm text-slate-500">or click to browse · .xlsx, .xls, .csv, .tsv · up to 50 MB · several files at once is fine</div>
      <input type="file" multiple accept=".xlsx,.xls,.xlsm,.csv,.tsv,.txt" className="hidden" onChange={(e) => onFiles([...(e.target.files || [])])} />
    </label>
  );
}

function Configure({ analysis, targetDataset, onDone }: { analysis: UploadResult; targetDataset?: string; onDone: (r: never) => void }) {
  const [sheetIdx, setSheetIdx] = useState(0);
  const sheet = analysis.sheets[sheetIdx];
  const datasets = useQuery({ queryKey: ["datasets"], queryFn: () => api<Dataset[]>("/api/datasets") });
  const best = sheet.matches[0];
  const [dest, setDest] = useState<"new" | "existing">(targetDataset || best ? "existing" : "new");
  const [datasetId, setDatasetId] = useState<string>(targetDataset || best?.dataset_id || "");
  const [mode, setMode] = useState<Mode>(best?.suggested_mode || "merge");
  const [name, setName] = useState(analysis.filename.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " "));
  const [pk, setPk] = useState<string[]>(sheet.suggested_primary_key);
  const target = datasets.data?.find((d) => d.id === datasetId);
  const [mapping, setMapping] = useState<Record<string, string | null>>({});
  const qc = useQueryClient();
  const toast = useToast();

  useEffect(() => {
    setPk(sheet.suggested_primary_key);
    const b = sheet.matches[0];
    if (!targetDataset) {
      setDest(b ? "existing" : "new");
      if (b) {
        setDatasetId(b.dataset_id);
        setMode(b.suggested_mode);
      }
    }
  }, [sheetIdx, sheet, targetDataset]);

  // default mapping: case-insensitive name match, else new column
  useEffect(() => {
    if (!target) return;
    const norm = (s: string) => s.toLowerCase().replace(/[^a-z0-9]/g, "");
    const m: Record<string, string | null> = {};
    sheet.columns.forEach((c) => {
      const hit = target.columns.find((t) => norm(t.name) === norm(c.name));
      m[c.name] = hit ? hit.name : c.name;
    });
    setMapping(m);
    setPk(target.primary_key.length ? target.primary_key : []);
  }, [target, sheet]);

  const commit = useMutation({
    mutationFn: () =>
      api(`/api/uploads/${analysis.id}/commit`, {
        body:
          dest === "new"
            ? { mode: "create", sheet: sheet.name, name, primary_key: pk }
            : { mode, sheet: sheet.name, dataset_id: datasetId, primary_key: pk, mapping },
      }),
    onSuccess: (r) => {
      qc.invalidateQueries();
      toast("Data imported");
      onDone(r as never);
    },
  });

  const unmappedTargets = target ? target.columns.filter((t) => !Object.values(mapping).includes(t.name)).map((t) => t.name) : [];
  const pkCols = dest === "existing" && target ? target.columns : sheet.columns;

  return (
    <div className="space-y-5">
      {analysis.sheets.length > 1 && (
        <div>
          <div className="mb-1.5 text-xs font-medium text-slate-600">This workbook has {analysis.sheets.length} sheets with data. Choose one to import (import the others afterwards from the same file).</div>
          <div className="flex flex-wrap gap-1.5">
            {analysis.sheets.map((s, i) => (
              <button key={s.name} onClick={() => setSheetIdx(i)} className={cn("rounded-lg border px-3 py-1.5 text-sm", i === sheetIdx ? "border-brand-500 bg-brand-50 font-medium text-brand-700" : "border-slate-200 text-slate-600")}>
                {s.name} <span className="text-xs text-slate-400">({s.rows.toLocaleString()})</span>
              </button>
            ))}
          </div>
        </div>
      )}

      <SheetSummary sheet={sheet} format={analysis.format} size={analysis.size_bytes} />

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)]">
        <div className="min-w-0 space-y-4">
          <div className="grid grid-cols-2 gap-2">
            {(["new", "existing"] as const).map((d) => (
              <button
                key={d}
                onClick={() => setDest(d)}
                disabled={d === "existing" && !datasets.data?.length}
                className={cn("rounded-xl border p-3 text-left disabled:opacity-40", dest === d ? "border-brand-500 bg-brand-50/60 ring-2 ring-brand-500/20" : "border-slate-200")}
              >
                <div className="flex items-center gap-1.5 text-sm font-semibold text-navy-900">
                  {d === "new" ? <Plus className="size-4" /> : <RefreshCcw className="size-4" />}
                  {d === "new" ? "New dataset" : "Update a dataset"}
                </div>
                <div className="mt-0.5 text-xs text-slate-500">{d === "new" ? "Create version 1 from this file" : "Add a new version to existing data"}</div>
              </button>
            ))}
          </div>
          {best && dest === "new" && (
            <div className="flex items-start gap-2 rounded-lg bg-amber-50 p-2.5 text-xs text-amber-900">
              <AlertTriangle className="mt-0.5 size-3.5 shrink-0" /> This looks like an update to <b>{best.name}</b> ({Math.round(best.score * 100)}% column match). Consider updating it instead of creating a duplicate dataset.
            </div>
          )}
          {dest === "new" ? (
            <Field label="Dataset name">
              <Input value={name} onChange={(e) => setName(e.target.value)} />
            </Field>
          ) : (
            <>
              <Field label="Dataset to update">
                <Select value={datasetId} onChange={(e) => setDatasetId(e.target.value)}>
                  <option value="">Choose…</option>
                  {datasets.data?.map((d) => {
                    const m = sheet.matches.find((x) => x.dataset_id === d.id);
                    return (
                      <option key={d.id} value={d.id}>
                        {d.name} · v{d.current_version}
                        {m ? ` · ${Math.round(m.score * 100)}% match` : ""}
                      </option>
                    );
                  })}
                </Select>
              </Field>
              <div className="space-y-1.5">
                {MODES.map((m) => (
                  <label key={m.key} className={cn("flex cursor-pointer gap-2.5 rounded-lg border p-2.5", mode === m.key ? "border-brand-500 bg-brand-50/50" : "border-slate-200")}>
                    <input type="radio" className="mt-1 accent-brand-600" checked={mode === m.key} onChange={() => setMode(m.key)} />
                    <div>
                      <div className="flex items-center gap-1.5 text-sm font-medium text-navy-900">
                        <m.icon className="size-3.5" /> {m.label}
                      </div>
                      <div className="text-xs text-slate-500">{m.text}</div>
                    </div>
                  </label>
                ))}
              </div>
            </>
          )}
          <Field label="Primary key (unique record identifier)" hint={dest === "existing" && mode === "merge" ? "Required for merge" : "Used to detect duplicates and changes between versions"}>
            <div className="flex flex-wrap gap-1">
              {pkCols.map((c) => (
                <button
                  key={c.name}
                  onClick={() => setPk(pk.includes(c.name) ? pk.filter((x) => x !== c.name) : [...pk, c.name])}
                  className={cn("rounded-md border px-2 py-0.5 text-xs", pk.includes(c.name) ? "border-brand-500 bg-brand-600 text-white" : "border-slate-200 text-slate-600 hover:border-slate-300")}
                >
                  {c.name}
                </button>
              ))}
            </div>
          </Field>
        </div>

        <div className="min-w-0">
          {dest === "existing" && target ? (
            <>
              <div className="mb-1.5 text-xs font-medium text-slate-600">Column mapping: file column → dataset column</div>
              <div className="max-h-80 overflow-y-auto rounded-lg border border-slate-200 scrollbar-thin">
                <table className="w-full text-xs">
                  <tbody>
                    {sheet.columns.map((c) => (
                      <tr key={c.name} className="border-b border-slate-100 last:border-0">
                        <td className="px-2.5 py-1.5 font-medium text-slate-700">
                          {c.name} <Badge tone={TYPE_TONE[c.semantic_type]}>{c.semantic_type}</Badge>
                        </td>
                        <td className="w-1/2 px-2 py-1">
                          <Select className="h-8 text-xs" value={mapping[c.name] === null ? "__ignore" : mapping[c.name] || ""} onChange={(e) => setMapping({ ...mapping, [c.name]: e.target.value === "__ignore" ? null : e.target.value })}>
                            {target.columns.map((t) => (
                              <option key={t.name} value={t.name}>
                                {t.name}
                              </option>
                            ))}
                            {!target.columns.some((t) => t.name === c.name) && <option value={c.name}>+ New column “{c.name}”</option>}
                            <option value="__ignore">Ignore this column</option>
                          </Select>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {unmappedTargets.length > 0 && <p className="mt-2 text-xs text-amber-700">Not in this file (left empty for new rows): {unmappedTargets.join(", ")}</p>}
            </>
          ) : (
            <Preview sheet={sheet} />
          )}
        </div>
      </div>

      {commit.error && <ErrorBox error={commit.error} />}
      <div className="flex items-center justify-end gap-2 border-t border-slate-100 pt-4">
        <span className="mr-auto text-xs text-slate-500">Nothing is overwritten. Every import creates a new version you can compare or restore.</span>
        <Button
          loading={commit.isPending}
          disabled={(dest === "new" && !name.trim()) || (dest === "existing" && (!datasetId || (mode === "merge" && !pk.length)))}
          onClick={() => commit.mutate()}
          icon={<CheckCircle2 className="size-4" />}
        >
          {dest === "new" ? "Create dataset" : `${MODES.find((m) => m.key === mode)!.label.split(" ")[0]} into ${target?.name || "dataset"}`}
        </Button>
      </div>
    </div>
  );
}

function SheetSummary({ sheet, format, size }: { sheet: UploadSheet; format: string; size: number }) {
  const q = sheet.quality;
  return (
    <div className="grid gap-3 rounded-xl bg-slate-50 p-3 sm:grid-cols-[auto_1fr]">
      <div className="flex items-center gap-3 pr-3 sm:border-r sm:border-slate-200">
        <FileSpreadsheet className="size-8 text-emerald-600" />
        <div>
          <div className="text-sm font-semibold text-navy-900">
            {sheet.rows.toLocaleString()} rows × {sheet.columns.length} columns
          </div>
          <div className="text-xs text-slate-500">
            {format.toUpperCase()} · {bytes(size)} · header on row {sheet.header_row + 1}
          </div>
          <div className="mt-1">
            <QualityPill score={q.score} />
          </div>
        </div>
      </div>
      <div className="flex flex-wrap content-start gap-1.5 text-xs">
        <Badge tone={q.missing_cells ? "amber" : "green"}>{q.missing_cells.toLocaleString()} missing values</Badge>
        <Badge tone={q.invalid_cells ? "red" : "green"}>{q.invalid_cells.toLocaleString()} invalid values</Badge>
        <Badge tone={q.duplicate_rows ? "amber" : "green"}>{q.duplicate_rows.toLocaleString()} duplicate rows</Badge>
        {q.duplicate_keys > 0 && <Badge tone="red">{q.duplicate_keys} duplicate keys</Badge>}
        {q.issues.slice(0, 6).map((i, k) => (
          <span key={k} className={cn("w-full", i.severity === "error" ? "text-red-700" : "text-amber-700")}>
            • {i.message}
          </span>
        ))}
      </div>
    </div>
  );
}

function Preview({ sheet }: { sheet: UploadSheet }) {
  const cols: Column[] = sheet.columns;
  return (
    <div>
      <div className="mb-1.5 text-xs font-medium text-slate-600">Preview (first {sheet.preview.length} rows) with detected types</div>
      <div className="max-h-80 overflow-auto rounded-lg border border-slate-200 scrollbar-thin">
        <table className="text-xs">
          <thead className="sticky top-0 bg-slate-50">
            <tr>
              {cols.map((c) => (
                <th key={c.name} className="whitespace-nowrap border-b border-slate-200 px-2.5 py-1.5 text-left">
                  <div className="font-semibold text-slate-700">{c.name}</div>
                  <div className="mt-0.5 flex gap-1">
                    <Badge tone={TYPE_TONE[c.semantic_type]}>{c.semantic_type}</Badge>
                    {!!c.missing && <span className="text-[10px] font-normal text-amber-600">{c.missing} empty</span>}
                    {!!c.invalid && <span className="text-[10px] font-normal text-red-600">{c.invalid} invalid</span>}
                  </div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {sheet.preview.map((r, i) => (
              <tr key={i} className="border-b border-slate-50">
                {cols.map((c) => (
                  <td key={c.name} className={cn("whitespace-nowrap px-2.5 py-1", r[c.name] === null && "text-slate-300", typeof r[c.name] === "number" && "text-right tabular-nums")}>
                    {fmtCell(r[c.name], c.data_type)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function ChangeSummaryView({ s }: { s: ChangeSummary }) {
  const stats = useMemo(
    () => [
      { label: "New records", v: s.added, tone: "text-emerald-700" },
      { label: "Updated records", v: s.updated, tone: "text-brand-700" },
      { label: "Unchanged", v: s.unchanged, tone: "text-slate-600" },
      { label: "Duplicates detected", v: (s.duplicates_in_file || 0) + (s.duplicates_skipped || 0), tone: "text-amber-700" },
      { label: s.mode === "merge" ? "Not in this file (kept)" : "Records removed", v: s.mode === "merge" ? s.missing_from_file : s.removed, tone: "text-red-700" },
      { label: "Validation failures", v: s.validation_failures || 0, tone: s.validation_failures ? "text-red-700" : "text-slate-600" },
    ],
    [s],
  );
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
        {stats.map((x) => (
          <div key={x.label} className="rounded-lg border border-slate-200 p-2.5">
            <div className={cn("text-xl font-semibold tabular-nums", x.tone)}>{(x.v || 0).toLocaleString()}</div>
            <div className="text-xs text-slate-500">{x.label}</div>
          </div>
        ))}
      </div>
      <div className="text-xs text-slate-500">
        Rows: {s.rows_before?.toLocaleString()} → <b className="text-navy-900">{s.rows_after?.toLocaleString()}</b>
        {s.previous_version ? ` · version ${s.previous_version} → ${s.current_version}` : ` · version ${s.current_version}`}
        {s.new_columns?.length ? ` · new columns: ${s.new_columns.join(", ")}` : ""}
        {s.restored_from ? ` · restored from version ${s.restored_from}` : ""}
      </div>
      {s.samples?.updated?.length > 0 && (
        <div>
          <div className="mb-1 text-xs font-semibold text-slate-600">Sample of updated records</div>
          <div className="max-h-48 overflow-y-auto rounded-lg border border-slate-200 text-xs scrollbar-thin">
            {s.samples.updated.map((u, i) => (
              <div key={i} className="border-b border-slate-100 px-2.5 py-1.5 last:border-0">
                <span className="font-medium text-navy-900">{Object.values(u.key).join(" / ")}</span>{" "}
                {Object.entries(u.changes).map(([c, ch]) => (
                  <span key={c} className="mr-2 text-slate-600">
                    {c}: <span className="text-red-600 line-through">{fmtCell(ch.old)}</span> → <span className="text-emerald-700">{fmtCell(ch.new)}</span>
                  </span>
                ))}
              </div>
            ))}
          </div>
        </div>
      )}
      {!!s.validation_issues?.length && (
        <div className="rounded-lg bg-amber-50 p-2.5 text-xs text-amber-900">
          {s.validation_issues.slice(0, 5).map((i, k) => (
            <div key={k}>• {i.message}</div>
          ))}
        </div>
      )}
    </div>
  );
}

function Summary({ result, hasNext, onNext, onClose }: { result: { dataset: Dataset; version: { version: number; change_summary: ChangeSummary } }; hasNext: boolean; onNext: () => void; onClose: () => void }) {
  const nav = useNavigate();
  const gen = useMutation({
    mutationFn: () => api<Dashboard>("/api/dashboards/generate", { body: { dataset_id: result.dataset.id } }),
    onSuccess: (d) => {
      onClose();
      nav(`/dashboards/${d.id}`);
    },
  });
  return (
    <div className="space-y-4">
      <div className="flex items-center gap-3 rounded-xl bg-emerald-50 p-3">
        <CheckCircle2 className="size-6 text-emerald-600" />
        <div>
          <div className="font-semibold text-emerald-900">
            {result.dataset.name} is now at version {result.version.version}
          </div>
          <div className="text-xs text-emerald-800">Dashboards using this dataset show the new data immediately.</div>
        </div>
      </div>
      <ChangeSummaryView s={result.version.change_summary} />
      <div className="flex flex-wrap justify-end gap-2 border-t border-slate-100 pt-4">
        <Button variant="secondary" onClick={() => { onClose(); nav(`/workspace/${result.dataset.id}`); }}>
          Open dataset
        </Button>
        <Button variant="secondary" loading={gen.isPending} onClick={() => gen.mutate()} icon={<LayoutDashboard className="size-4" />}>
          Auto-build a dashboard
        </Button>
        <Button onClick={hasNext ? onNext : onClose}>{hasNext ? "Next file" : "Done"}</Button>
      </div>
    </div>
  );
}
