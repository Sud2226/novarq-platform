"use client";
import Link from "next/link";
import { useRef, useState } from "react";
import { AlertTriangle, FileScan, Upload } from "lucide-react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Card, Empty, Input, Loading, PageHeader, Select, StatusBadge, Table, Td, Th, useToast } from "@/components/ui";
import { fmtDate, titleCase } from "@/lib/utils";

const TYPES = ["invoice", "purchase_order", "bank_statement", "delivery_challan", "kyc", "contract", "expense_bill", "resume", "application_form", "other"];

export default function Documents() {
  const [type, setType] = useState("");
  const [q, setQ] = useState("");
  const { data, loading, reload } = useApi<any[]>(`/documents?${type ? `doc_type=${type}&` : ""}${q ? `q=${encodeURIComponent(q)}` : ""}`);
  const { can } = useAuth();
  const toast = useToast();
  const file = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [forceType, setForceType] = useState("");

  async function upload(files: FileList | null) {
    if (!files?.length) return;
    setBusy(true);
    try {
      let last: any;
      for (const f of Array.from(files)) {
        const fd = new FormData(); fd.append("file", f); if (forceType) fd.append("doc_type", forceType);
        last = await api("/documents", { form: fd });
        toast(`${last.filename}: ${last.status === "processed" ? `${titleCase(last.doc_type)} · ${last.fields.length} fields` : last.error || last.status}`);
      }
      reload(true);
      if (files.length === 1 && last) window.location.href = `/documents/${last.id}`;
    } catch (e: any) { toast(e.message, "err"); } finally { setBusy(false); if (file.current) file.current.value = ""; }
  }

  return (
    <div>
      <PageHeader title="Document Intelligence" description="OCR (Tesseract + PyMuPDF + OpenCV), classification, field extraction, validation and duplicate detection." icon={<FileScan className="h-5 w-5" />}
        actions={can("documents.write") && <>
          <Select className="w-44" value={forceType} onChange={setForceType} placeholder="Auto-classify" options={TYPES.map((t) => ({ value: t, label: `Treat as ${titleCase(t)}` }))} />
          <input ref={file} type="file" hidden multiple accept=".pdf,.png,.jpg,.jpeg,.tif,.tiff,.docx,.xlsx,.csv" onChange={(e) => upload(e.target.files)} />
          <Button loading={busy} onClick={() => file.current?.click()}><Upload className="h-4 w-4" />{busy ? "Processing…" : "Upload & process"}</Button>
        </>} />
      <div className="mb-4 flex gap-2">
        <Input className="max-w-xs" placeholder="Search file name" value={q} onChange={(e) => setQ(e.target.value)} />
        <Select className="w-48" value={type} onChange={setType} placeholder="All document types" options={TYPES.map((t) => ({ value: t, label: titleCase(t) }))} />
      </div>
      <Card>
        {loading ? <Loading /> : (data || []).length === 0 ? <Empty title="No documents" description="Upload PDF, JPG, PNG, TIFF, DOCX, XLSX or CSV files. Try samples/invoice_kaveri_KPS-2026-1187.pdf." /> : (
          <Table>
            <thead><tr><Th>Document</Th><Th>Type</Th><Th>Status</Th><Th>Source</Th><Th>Pages</Th><Th>Review flags</Th><Th>Uploaded</Th></tr></thead>
            <tbody>
              {data!.map((d) => (
                <tr key={d.id} className="hover:bg-slate-50/60">
                  <Td><Link className="font-medium text-navy-900 hover:text-electric-600" href={`/documents/${d.id}`}>{d.filename}</Link>{d.duplicate_of_id && <Badge tone="red" className="ml-2">duplicate file</Badge>}</Td>
                  <Td>{d.doc_type ? <Badge tone="violet">{titleCase(d.doc_type)} {d.classification_confidence ? `${Math.round(d.classification_confidence * 100)}%` : ""}</Badge> : "—"}</Td>
                  <Td><StatusBadge status={d.status} /></Td>
                  <Td>{titleCase(d.source)}</Td>
                  <Td>{d.page_count}</Td>
                  <Td>{d.low_confidence_count + d.invalid_count > 0 ? <span className="flex items-center gap-1 text-xs text-amber-700"><AlertTriangle className="h-3.5 w-3.5" />{d.low_confidence_count} uncertain · {d.invalid_count} invalid</span> : <span className="text-xs text-slate-400">—</span>}</Td>
                  <Td className="text-xs">{fmtDate(d.created_at)}</Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>
    </div>
  );
}
