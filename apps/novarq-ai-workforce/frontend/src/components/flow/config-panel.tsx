"use client";
import { useEffect, useState } from "react";
import { Trash2 } from "lucide-react";
import { useApi } from "@/lib/hooks";
import { Button, Field, Input, Select, Switch, Textarea } from "@/components/ui";
import type { CatalogNode } from "./nodes";
import { NodeIcon, CATEGORY_STYLE } from "./nodes";
import { cn } from "@/lib/utils";

function JsonField({ value, onChange }: { value: any; onChange: (v: any) => void }) {
  const [text, setText] = useState(() => (value === undefined || value === null ? "" : typeof value === "string" ? value : JSON.stringify(value, null, 2)));
  const [bad, setBad] = useState(false);
  return (
    <>
      <Textarea className={cn("font-mono text-xs", bad && "border-rose-400")} rows={6} value={text} onChange={(e) => {
        setText(e.target.value);
        if (!e.target.value.trim()) { setBad(false); onChange(undefined); return; }
        try { onChange(JSON.parse(e.target.value)); setBad(false); } catch { setBad(true); }
      }} />
      {bad && <p className="mt-1 text-xs text-rose-600">Invalid JSON (not saved until valid)</p>}
    </>
  );
}

export function NodeConfigPanel({ node, spec, onChange, onDelete, readOnly }: { node: any; spec: CatalogNode; onChange: (data: any) => void; onDelete: () => void; readOnly?: boolean }) {
  const cfg = node.data.config || {};
  const { data: creds } = useApi<any[]>(spec.fields.some((f) => f.type === "credential") ? "/credentials" : null);
  const { data: integ } = useApi<any[]>(spec.fields.some((f) => f.type === "integration") ? "/integrations" : null);
  const setCfg = (k: string, v: any) => onChange({ ...node.data, config: { ...cfg, [k]: v } });
  useEffect(() => {}, [node.id]);
  return (
    <div className="space-y-4">
      <div className="flex items-start gap-3">
        <div className={cn("flex h-9 w-9 shrink-0 items-center justify-center rounded-lg", CATEGORY_STYLE[spec.category])}><NodeIcon icon={spec.icon} className="h-4 w-4" /></div>
        <div className="min-w-0 flex-1"><p className="text-sm font-semibold text-slate-900">{spec.label}</p><p className="text-xs text-slate-500">{spec.description}</p></div>
      </div>
      <Field label="Step label"><Input disabled={readOnly} value={node.data.label || ""} onChange={(e) => onChange({ ...node.data, label: e.target.value })} /></Field>
      {spec.fields.map((f) => {
        const v = cfg[f.key];
        let input: React.ReactNode;
        if (f.type === "select") input = <Select disabled={readOnly} value={v ?? f.default ?? ""} onChange={(x) => setCfg(f.key, x)} options={f.options || []} />;
        else if (f.type === "boolean") input = <Switch checked={v ?? f.default ?? false} onChange={(x) => !readOnly && setCfg(f.key, x)} />;
        else if (f.type === "number") input = <Input disabled={readOnly} type="number" value={v ?? f.default ?? ""} onChange={(e) => setCfg(f.key, e.target.value === "" ? undefined : Number(e.target.value))} />;
        else if (f.type === "textarea") input = <Textarea disabled={readOnly} value={v ?? ""} onChange={(e) => setCfg(f.key, e.target.value)} />;
        else if (f.type === "json") input = <JsonField key={node.id + f.key} value={v ?? f.default} onChange={(x) => setCfg(f.key, x)} />;
        else if (f.type === "credential") input = <Select disabled={readOnly} value={v ?? ""} onChange={(x) => setCfg(f.key, x)} placeholder="Select credential" options={(creds || []).map((c) => ({ value: c.id, label: `${c.name} (${c.kind})` }))} />;
        else if (f.type === "integration") input = <Select disabled={readOnly} value={v ?? ""} onChange={(x) => setCfg(f.key, x)} placeholder="None" options={(integ || []).filter((i) => !f.kind || i.type === f.kind).map((i) => ({ value: i.id, label: i.name }))} />;
        else input = <Input disabled={readOnly} value={v ?? ""} placeholder={f.default ? String(f.default) : ""} onChange={(e) => setCfg(f.key, e.target.value)} className="font-mono text-xs" />;
        return <Field key={f.key} label={f.label}>{input}</Field>;
      })}
      {spec.type !== "trigger.start" && (
        <div className="space-y-3 rounded-lg border border-slate-100 bg-slate-50/60 p-3">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Reliability</p>
          <div className="grid grid-cols-2 gap-2">
            <Field label="Retries"><Input disabled={readOnly} type="number" min={0} max={10} value={cfg.retries ?? ""} placeholder="workflow default" onChange={(e) => setCfg("retries", e.target.value === "" ? undefined : Number(e.target.value))} /></Field>
            <Field label="Timeout (s)"><Input disabled={readOnly} type="number" min={1} value={cfg.timeout_seconds ?? ""} placeholder="300" onChange={(e) => setCfg("timeout_seconds", e.target.value === "" ? undefined : Number(e.target.value))} /></Field>
          </div>
          <Switch checked={!!cfg.continue_on_error} onChange={(x) => !readOnly && setCfg("continue_on_error", x)} label={<span className="text-xs text-slate-600">Continue on error</span>} />
          <p className="text-[11px] text-slate-500">Connect the orange <b>error</b> handle to route failures to a recovery step.</p>
        </div>
      )}
      <div className="rounded-lg bg-navy-900 p-3 text-[11px] text-slate-300">
        <p className="mb-1 font-semibold text-white">Template variables</p>
        <p><code className="text-electric-400">{"{{trigger.email_id}}"}</code> trigger payload · <code className="text-electric-400">{"{{inputs.name}}"}</code> input parameter</p>
        <p><code className="text-electric-400">{"{{nodes.<step_id>.field}}"}</code> output of a previous step · <code className="text-electric-400">{"{{item}}"}</code> current loop item</p>
        <p className="mt-1 text-slate-400">Step id: <code className="text-white">{node.id}</code></p>
      </div>
      {!readOnly && spec.type !== "trigger.start" && <Button variant="ghost" className="w-full text-rose-600" onClick={onDelete}><Trash2 className="h-4 w-4" />Delete step</Button>}
    </div>
  );
}
