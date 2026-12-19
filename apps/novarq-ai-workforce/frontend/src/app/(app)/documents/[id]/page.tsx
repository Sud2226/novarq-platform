"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { AlertTriangle, ArrowLeft, CheckCircle2, ChevronLeft, ChevronRight, Download, RefreshCw, XCircle } from "lucide-react";
import { api, blobUrl, download } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Card, CardHeader, Empty, Input, Loading, Select, Spinner, StatusBadge, Table, Tabs, Td, Th, useToast } from "@/components/ui";
import { cn, fmtDate, titleCase } from "@/lib/utils";

function ConfidenceBar({ v }: { v: number }) {
  const pct = Math.round(v * 100);
  return (
    <div className="flex items-center gap-1.5">
      <div className="h-1.5 w-14 overflow-hidden rounded-full bg-slate-100"><div className={cn("h-full rounded-full", v >= 0.9 ? "bg-emerald-500" : v >= 0.8 ? "bg-electric-500" : "bg-amber-400")} style={{ width: `${pct}%` }} /></div>
      <span className="text-[10px] tabular-nums text-slate-500">{pct}%</span>
    </div>
  );
}

export default function OcrWorkspace() {
  const { id } = useParams<{ id: string }>();
  const { data: d, reload, setData } = useApi<any>(`/documents/${id}`);
  const { data: allDocs } = useApi<any[]>("/documents?limit=200");
  const { can } = useAuth();
  const toast = useToast();
  const [page, setPage] = useState(1);
  const [img, setImg] = useState<string | null>(null);
  const [hover, setHover] = useState<string | null>(null);
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [tab, setTab] = useState("fields");
  const [busy, setBusy] = useState<string | null>(null);
  const [cmpId, setCmpId] = useState("");
  const { data: cmp } = useApi<any>(cmpId ? `/documents/${id}/compare/${cmpId}` : null);

  useEffect(() => {
    let url: string | null = null;
    if (d?.previewable) {
      setImg(null);
      blobUrl(`/documents/${id}/pages/${page}`).then((u) => { url = u; setImg(u); }).catch(() => setImg(null));
    }
    return () => { if (url) URL.revokeObjectURL(url); };
  }, [d?.previewable, id, page]);

  if (!d) return <Loading />;
  const editable = can("documents.write");
  const fields = d.fields as any[];
  const pageFields = fields.filter((f) => f.page === page && f.bbox);

  async function saveField(f: any) {
    const v = edits[f.id];
    if (v === undefined || v === f.value) return;
    setBusy(f.id);
    try { const r = await api(`/documents/${id}/fields/${f.id}`, { method: "PATCH", body: { value: v } }); setData({ ...r, duplicates: d.duplicates }); const e = { ...edits }; delete e[f.id]; setEdits(e); toast(`${f.label} corrected`); }
    catch (e: any) { toast(e.message, "err"); } finally { setBusy(null); }
  }

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Link href="/documents" className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100"><ArrowLeft className="h-4 w-4" /></Link>
        <div className="flex-1">
          <div className="flex flex-wrap items-center gap-2"><h1 className="text-lg font-semibold text-navy-900">{d.filename}</h1><StatusBadge status={d.status} />{d.doc_type && <Badge tone="violet">{titleCase(d.doc_type)}</Badge>}</div>
          <p className="text-xs text-slate-500">OCR Extraction Workspace · {d.ocr ? `${d.ocr.engine} · avg confidence ${Math.round(d.ocr.avg_confidence * 100)}% · ${d.ocr.processing_ms} ms` : "not processed"} · {d.page_count} page(s) · uploaded {fmtDate(d.created_at)}</p>
        </div>
        <Button variant="outline" size="sm" onClick={() => download(`/documents/${id}/file`, d.filename)}><Download className="h-4 w-4" />Original</Button>
        {editable && <>
          <Select className="w-40" value="" onChange={async (t) => { setBusy("re"); try { const r = await api(`/documents/${id}/process${t && t !== "auto" ? `?doc_type=${t}` : ""}`, { method: "POST" }); setData({ ...r, duplicates: d.duplicates }); reload(true); toast("Re-processed"); } catch (e: any) { toast(e.message, "err"); } finally { setBusy(null); } }}
            placeholder={busy === "re" ? "Processing…" : "Re-process as…"} options={["auto", "invoice", "purchase_order", "bank_statement", "other"].map((t) => ({ value: t, label: titleCase(t) }))} />
          {d.status !== "reviewed" && <Button size="sm" variant="success" onClick={async () => { const r = await api(`/documents/${id}/review`, { method: "POST" }); setData({ ...r, duplicates: d.duplicates }); toast("Marked as reviewed"); }}><CheckCircle2 className="h-4 w-4" />Mark reviewed</Button>}
        </>}
      </div>
      {d.error && <div className="mb-4 rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">{d.error}</div>}
      {d.duplicates?.length > 0 && (
        <div className="mb-4 rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">
          <AlertTriangle className="mr-1 inline h-4 w-4" /> Possible duplicate:{" "}
          {d.duplicates.map((x: any, i: number) => <span key={i} className="mr-2">{titleCase(x.type)}{x.document_id && <> (<Link className="underline" href={`/documents/${x.document_id}`}>{x.filename || "document"}</Link>)</>}{x.confirmation_ref && ` — ledger ref ${x.confirmation_ref}`}</span>)}
        </div>
      )}
      <div className="grid gap-5 xl:grid-cols-2">
        <Card className="overflow-hidden">
          <CardHeader title="Original document" description="Hover a field to highlight where it was read. Amber boxes are uncertain." action={d.page_count > 1 && (
            <div className="flex items-center gap-1 text-xs"><Button size="icon" variant="ghost" disabled={page <= 1} onClick={() => setPage(page - 1)}><ChevronLeft className="h-4 w-4" /></Button>{page} / {d.page_count}<Button size="icon" variant="ghost" disabled={page >= d.page_count} onClick={() => setPage(page + 1)}><ChevronRight className="h-4 w-4" /></Button></div>)} />
          <div className="max-h-[78vh] overflow-auto bg-slate-100 p-4 scrollbar-thin">
            {!d.previewable ? <Empty title="No visual preview for this file type" description="See the extracted text and tables on the right." /> : !img ? <div className="flex justify-center py-20"><Spinner /></div> : (
              <div className="relative mx-auto w-fit shadow-lg">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={img} alt={d.filename} className="block max-w-full" />
                {pageFields.map((f) => (
                  <div key={f.id} onMouseEnter={() => setHover(f.id)} onMouseLeave={() => setHover(null)} title={`${f.label}: ${f.value}`}
                    className={cn("absolute rounded-sm border-2 transition", hover === f.id ? "border-electric-500 bg-electric-500/20" : f.low_confidence || f.is_valid === false ? "border-amber-400 bg-amber-300/20" : "border-emerald-500/60 bg-emerald-400/10")}
                    style={{ left: `${f.bbox[0] * 100}%`, top: `${f.bbox[1] * 100}%`, width: `${(f.bbox[2] - f.bbox[0]) * 100}%`, height: `${(f.bbox[3] - f.bbox[1]) * 100}%`, margin: "-2px" }} />
                ))}
              </div>
            )}
          </div>
        </Card>
        <Card>
          <div className="border-b border-slate-100 px-5 py-3">
            <Tabs value={tab} onChange={setTab} tabs={[{ value: "fields", label: `Extracted fields (${fields.length})` }, { value: "tables", label: `Tables (${d.ocr?.tables?.length || 0})` }, { value: "text", label: "Full text" }, { value: "kv", label: "Key-values" }, { value: "json", label: "JSON" }, { value: "history", label: "History" }, { value: "compare", label: "Compare" }]} />
          </div>
          <div className="max-h-[74vh] overflow-y-auto scrollbar-thin">
            {tab === "fields" && (fields.length === 0 ? <Empty title="No fields extracted" description="Re-process the document as a specific type." /> : (
              <div className="divide-y divide-slate-100">
                {fields.map((f) => {
                  const uncertain = f.low_confidence || f.is_valid === false;
                  return (
                    <div key={f.id} onMouseEnter={() => { setHover(f.id); if (f.page && f.page !== page) setPage(f.page); }} onMouseLeave={() => setHover(null)} className={cn("px-5 py-3", uncertain && "bg-amber-50/60", hover === f.id && "bg-electric-50/60")}>
                      <div className="mb-1.5 flex items-center justify-between gap-2">
                        <p className="flex items-center gap-1.5 text-xs font-semibold text-slate-600">{f.label}{f.corrected && <Badge tone="blue">corrected</Badge>}{f.low_confidence && <Badge tone="amber">uncertain</Badge>}</p>
                        <ConfidenceBar v={f.confidence} />
                      </div>
                      <div className="flex gap-2">
                        <Input disabled={!editable} className={cn("font-medium", uncertain && "border-amber-300")} value={edits[f.id] ?? f.value ?? ""} placeholder="(not found)"
                          onChange={(e) => setEdits({ ...edits, [f.id]: e.target.value })} onKeyDown={(e) => e.key === "Enter" && saveField(f)} />
                        {edits[f.id] !== undefined && edits[f.id] !== f.value && <Button size="sm" loading={busy === f.id} onClick={() => saveField(f)}>Save</Button>}
                      </div>
                      {f.validation_message && <p className={cn("mt-1 flex items-center gap-1 text-[11px]", f.is_valid ? "text-emerald-600" : "text-rose-600")}>{f.is_valid ? <CheckCircle2 className="h-3 w-3" /> : <XCircle className="h-3 w-3" />}{f.validation_message}</p>}
                      {f.corrected && f.original_value !== f.value && <p className="mt-0.5 text-[11px] text-slate-400">OCR read: {f.original_value ?? "—"}</p>}
                    </div>
                  );
                })}
              </div>
            ))}
            {tab === "tables" && ((d.ocr?.tables || []).length === 0 ? <Empty title="No tables detected" /> : d.ocr.tables.map((t: any, i: number) => (
              <div key={i} className="p-4"><p className="mb-2 text-xs text-slate-500">Page {t.page}{t.sheet ? ` · ${t.sheet}` : ""}{t.kind ? ` · ${titleCase(t.kind)}` : ""}</p>
                <Table><thead><tr>{t.rows[0].map((h: string, j: number) => <Th key={j}>{h}</Th>)}</tr></thead><tbody>{t.rows.slice(1, 200).map((r: string[], j: number) => <tr key={j}>{r.map((c, k) => <Td key={k} className="text-xs">{c}</Td>)}</tr>)}</tbody></Table>
              </div>
            )))}
            {tab === "text" && <pre className="whitespace-pre-wrap p-5 font-mono text-xs leading-relaxed text-slate-700">{d.ocr?.full_text || "—"}</pre>}
            {tab === "kv" && ((d.ocr?.key_values || []).length === 0 ? <Empty title="No key-value pairs" /> : <Table><tbody>{d.ocr.key_values.map((kv: any, i: number) => <tr key={i}><Td className="text-xs font-medium">{kv.key}</Td><Td className="text-xs">{kv.value}</Td></tr>)}</tbody></Table>)}
            {tab === "json" && <pre className="m-4 overflow-auto rounded-lg bg-navy-950 p-4 text-[11px] text-slate-200">{JSON.stringify({ document_id: d.id, doc_type: d.doc_type, fields: Object.fromEntries(fields.map((f) => [f.key, { value: f.value, confidence: f.confidence, valid: f.is_valid }])), tables: d.ocr?.tables }, null, 2)}</pre>}
            {tab === "history" && <div className="divide-y divide-slate-100">{(d.history || []).map((h: any, i: number) => <div key={i} className="px-5 py-3 text-sm"><p className="font-medium text-slate-800">{titleCase(h.event)}</p><p className="text-xs text-slate-500">{fmtDate(h.created_at)} · {Object.entries(h.details || {}).filter(([, v]) => v !== null).map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : v}`).join(" · ")}</p></div>)}</div>}
            {tab === "compare" && (
              <div className="p-5">
                <Select value={cmpId} onChange={setCmpId} placeholder="Compare with another document…" options={(allDocs || []).filter((x) => x.id !== id).map((x) => ({ value: x.id, label: `${x.filename} (${x.doc_type || "—"})` }))} />
                {cmp && <Table className="mt-4"><thead><tr><Th>Field</Th><Th>This document</Th><Th>{cmp.b.filename}</Th><Th></Th></tr></thead><tbody>{cmp.fields.map((r: any) => <tr key={r.key}><Td className="text-xs font-medium">{r.key}</Td><Td className="text-xs">{r.a ?? "—"}</Td><Td className="text-xs">{r.b ?? "—"}</Td><Td>{r.match ? <CheckCircle2 className="h-4 w-4 text-emerald-500" /> : <XCircle className="h-4 w-4 text-rose-500" />}</Td></tr>)}</tbody></Table>}
              </div>
            )}
          </div>
        </Card>
      </div>
    </div>
  );
}
