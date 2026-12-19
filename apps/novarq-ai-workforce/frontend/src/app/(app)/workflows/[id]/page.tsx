"use client";
import "@xyflow/react/dist/style.css";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { addEdge, Background, Controls, MiniMap, ReactFlow, ReactFlowProvider, useEdgesState, useNodesState, useReactFlow, type Connection } from "@xyflow/react";
import { ArrowLeft, CheckCircle2, History, Pause, Play, Save, Search, Settings2, ShieldAlert, Zap } from "lucide-react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useAuth } from "@/lib/auth";
import { Badge, Button, ErrorBox, Field, Input, Loading, Modal, Select, StatusBadge, Switch, Tabs, Textarea, useToast } from "@/components/ui";
import { CatalogNode, edgeStyle, fromFlow, NodeIcon, nodeTypes, toFlow, CATEGORY_STYLE } from "@/components/flow/nodes";
import { NodeConfigPanel } from "@/components/flow/config-panel";
import { TRIGGER_TYPES } from "@/lib/constants";
import { cn, fmtDate, timeAgo } from "@/lib/utils";

function Palette({ catalog, onAdd }: { catalog: CatalogNode[]; onAdd: (t: string) => void }) {
  const [q, setQ] = useState("");
  const groups = useMemo(() => {
    const g: Record<string, CatalogNode[]> = {};
    catalog.filter((c) => c.type !== "trigger.start" && (c.label + c.category + c.description).toLowerCase().includes(q.toLowerCase())).forEach((c) => (g[c.category] = [...(g[c.category] || []), c]));
    return g;
  }, [catalog, q]);
  return (
    <div className="flex h-full flex-col">
      <div className="relative p-3"><Search className="absolute left-5 top-5 h-4 w-4 text-slate-400" /><Input className="pl-8" placeholder="Search actions" value={q} onChange={(e) => setQ(e.target.value)} /></div>
      <div className="flex-1 space-y-4 overflow-y-auto px-3 pb-4 scrollbar-thin">
        {Object.entries(groups).map(([cat, items]) => (
          <div key={cat}>
            <p className="mb-1.5 text-[10px] font-semibold uppercase tracking-[0.12em] text-slate-400">{cat}</p>
            <div className="space-y-1">
              {items.map((c) => (
                <div key={c.type} draggable onDragStart={(e) => e.dataTransfer.setData("application/novarq-node", c.type)} onDoubleClick={() => onAdd(c.type)}
                  title={c.description + " (drag onto canvas or double-click)"} className="flex cursor-grab items-center gap-2 rounded-lg border border-transparent px-2 py-1.5 text-[13px] hover:border-slate-200 hover:bg-white active:cursor-grabbing">
                  <span className={cn("flex h-6 w-6 items-center justify-center rounded-md", CATEGORY_STYLE[c.category])}><NodeIcon icon={c.icon} className="h-3.5 w-3.5" /></span>
                  <span className="truncate text-slate-700">{c.label}</span>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function WorkflowSettings({ wf, onSaved, readOnly }: { wf: any; onSaved: () => void; readOnly: boolean }) {
  const [f, setF] = useState(() => ({ name: wf.name, description: wf.description || "", trigger_type: wf.trigger_type, trigger_config: wf.trigger_config || {}, digital_employee_id: wf.digital_employee_id || "",
    retry_config: wf.retry_config || { max_retries: 1, delay_seconds: 2 }, timeout_seconds: wf.timeout_seconds, requires_approval: wf.requires_approval, input_params: wf.input_params || [] }));
  const { data: emps } = useApi<any[]>("/employees");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const tc = f.trigger_config;
  const setTc = (k: string, v: any) => setF({ ...f, trigger_config: { ...tc, [k]: v } });
  async function save() {
    setBusy(true); setErr(null);
    try { await api(`/workflows/${wf.id}`, { method: "PATCH", body: { ...f, digital_employee_id: f.digital_employee_id || null } }); toast("Workflow settings saved"); onSaved(); } catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  }
  return (
    <div className="space-y-4">
      <ErrorBox message={err} />
      <Field label="Name"><Input disabled={readOnly} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
      <Field label="Description"><Textarea disabled={readOnly} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></Field>
      <Field label="Digital employee"><Select disabled={readOnly} value={f.digital_employee_id} onChange={(v) => setF({ ...f, digital_employee_id: v })} placeholder="None" options={(emps || []).map((e) => ({ value: e.id, label: e.name }))} /></Field>
      <Field label="Trigger type"><Select disabled={readOnly} value={f.trigger_type} onChange={(v) => setF({ ...f, trigger_type: v, trigger_config: v === "schedule" ? { cron: "0 9 * * *" } : {} })} options={TRIGGER_TYPES} /></Field>
      {f.trigger_type === "schedule" && <Field label="Cron expression" hint="UTC, e.g. 0 9 * * * = daily 09:00"><Input className="font-mono" value={tc.cron || ""} onChange={(e) => setTc("cron", e.target.value)} /></Field>}
      {f.trigger_type === "email" && (<>
        <Field label="Only intent"><Select value={tc.intent || ""} onChange={(v) => setTc("intent", v)} placeholder="Any" options={["invoice", "purchase_order", "sales_enquiry", "support", "payment", "hr", "general"]} /></Field>
        <Field label="Subject contains"><Input value={tc.subject_contains || ""} onChange={(e) => setTc("subject_contains", e.target.value)} /></Field>
        <Switch checked={!!tc.has_attachments} onChange={(v) => setTc("has_attachments", v)} label="Only emails with attachments" />
      </>)}
      {f.trigger_type === "file" && <Field label="File extensions" hint="comma separated"><Input value={tc.extensions || ""} onChange={(e) => setTc("extensions", e.target.value)} placeholder=".pdf,.csv" /></Field>}
      {f.trigger_type === "event" && <Field label="Database event"><Select value={tc.event || ""} onChange={(v) => setTc("event", v)} placeholder="Select" options={["invoice.posted", "lead.created"]} /></Field>}
      {f.trigger_type === "webhook" && wf.webhook_path && <Field label="Webhook URL (POST JSON)"><Input readOnly className="font-mono text-xs" value={`${typeof window !== "undefined" ? window.location.origin : ""}${wf.webhook_path}`} /></Field>}
      {f.trigger_type === "api" && <p className="rounded-lg bg-slate-50 p-2 font-mono text-[11px] text-slate-600">POST /api/v1/workflows/{wf.id}/run<br />X-API-Key: &lt;key with workflows.execute&gt;</p>}
      <div className="grid grid-cols-3 gap-2">
        <Field label="Retries"><Input disabled={readOnly} type="number" value={f.retry_config.max_retries} onChange={(e) => setF({ ...f, retry_config: { ...f.retry_config, max_retries: Number(e.target.value) } })} /></Field>
        <Field label="Delay (s)"><Input disabled={readOnly} type="number" value={f.retry_config.delay_seconds} onChange={(e) => setF({ ...f, retry_config: { ...f.retry_config, delay_seconds: Number(e.target.value) } })} /></Field>
        <Field label="Timeout (s)"><Input disabled={readOnly} type="number" value={f.timeout_seconds} onChange={(e) => setF({ ...f, timeout_seconds: Number(e.target.value) })} /></Field>
      </div>
      <Field label="Input parameters" hint="name=default, one per line">
        <Textarea disabled={readOnly} className="font-mono text-xs" value={f.input_params.map((p: any) => `${p.name}=${p.default ?? ""}`).join("\n")}
          onChange={(e) => setF({ ...f, input_params: e.target.value.split("\n").filter((l) => l.trim()).map((l) => { const [n, ...d] = l.split("="); return { name: n.trim(), default: d.join("=").trim() }; }) })} />
      </Field>
      {!readOnly && <Button className="w-full" onClick={save} loading={busy}>Save settings</Button>}
    </div>
  );
}

function Designer() {
  const { id } = useParams<{ id: string }>();
  const { data: wf, reload } = useApi<any>(`/workflows/${id}`);
  const { data: catalog } = useApi<CatalogNode[]>("/catalog/nodes");
  const { data: versions, reload: reloadVersions } = useApi<any[]>(`/workflows/${id}/versions`);
  const { data: runs, reload: reloadRuns } = useApi<any>(`/executions?workflow_id=${id}&limit=8`, { poll: 5000 });
  const { can } = useAuth();
  const readOnly = !can("workflows.write");
  const toast = useToast();
  const [nodes, setNodes, onNodesChange] = useNodesState<any>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<any>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [panel, setPanel] = useState("step");
  const [dirty, setDirty] = useState(false);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState<string | null>(null);
  const [runOpen, setRunOpen] = useState(false);
  const [inputs, setInputs] = useState<Record<string, string>>({});
  const loadedVersion = useRef<number | null>(null);
  const rf = useReactFlow();
  const wrapper = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (wf && catalog && loadedVersion.current !== wf.version) {
      const g = toFlow(wf.graph, catalog);
      setNodes(g.nodes); setEdges(g.edges); loadedVersion.current = wf.version; setDirty(false);
      setTimeout(() => rf.fitView({ padding: 0.2 }), 50);
    }
  }, [wf, catalog, setNodes, setEdges, rf]);

  const spec = (t: string) => catalog?.find((c) => c.type === t);
  const onConnect = useCallback((c: Connection) => { setEdges((es) => addEdge(edgeStyle({ ...c, id: `e_${c.source}_${c.target}_${c.sourceHandle || "d"}_${Date.now() % 10000}` }), es)); setDirty(true); }, [setEdges]);

  function addNode(type: string, position?: { x: number; y: number }) {
    const s = spec(type);
    if (!s) return;
    const base = type.split(".").pop()!.replace(/[^a-z_]/g, "_");
    let n = 1;
    while (nodes.some((x) => x.id === `${base}_${n}`)) n++;
    const cfg: Record<string, any> = {};
    s.fields.forEach((f) => { if (f.default !== undefined && f.type !== "json") cfg[f.key] = f.default; });
    const pos = position || { x: 80 + (nodes.length % 4) * 40, y: 80 + nodes.length * 60 };
    const node = { id: `${base}_${n}`, type: "action", position: pos, data: { nodeType: type, label: s.label, config: cfg, spec: s } };
    setNodes((ns) => [...ns, node]); setSelected(node.id); setPanel("step"); setDirty(true);
  }

  function onDrop(e: React.DragEvent) {
    e.preventDefault();
    const t = e.dataTransfer.getData("application/novarq-node");
    if (!t || readOnly) return;
    addNode(t, rf.screenToFlowPosition({ x: e.clientX, y: e.clientY }));
  }

  async function save() {
    setBusy("save"); setErrors([]);
    try {
      const r = await api(`/workflows/${id}/graph`, { method: "PUT", body: { graph: fromFlow(nodes, edges) } });
      loadedVersion.current = r.version; setDirty(false); toast(`Saved as version ${r.version}`); reload(true); reloadVersions(true);
    } catch (e: any) { setErrors((e.detail?.errors as string[]) || [e.message]); } finally { setBusy(null); }
  }
  async function validate() {
    const r = await api("/workflows/validate", { body: { graph: fromFlow(nodes, edges) } });
    setErrors(r.errors); if (!r.errors.length) toast("Workflow is valid");
  }
  async function run() {
    setBusy("run");
    try {
      if (dirty) await save();
      const ex = await api(`/workflows/${id}/run`, { body: { inputs } });
      setRunOpen(false); toast(`Run started: ${ex.status.replace("_", " ")}`); reloadRuns(true);
    } catch (e: any) { toast(e.message, "err"); } finally { setBusy(null); }
  }
  async function setStatus(s: string) {
    try { await api(`/workflows/${id}/status/${s}`, { method: "POST" }); toast(`Workflow ${s}`); reload(true); } catch (e: any) { toast(e.message, "err"); }
  }

  if (!wf || !catalog) return <Loading />;
  const sel = nodes.find((n) => n.id === selected);

  return (
    <div className="-m-4 flex h-[calc(100vh-56px)] flex-col lg:-m-8">
      <div className="flex flex-wrap items-center gap-3 border-b border-slate-200 bg-white px-4 py-2.5">
        <Link href="/builder" className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100"><ArrowLeft className="h-4 w-4" /></Link>
        <div className="min-w-0">
          <div className="flex items-center gap-2"><p className="truncate font-semibold text-navy-900">{wf.name}</p><StatusBadge status={wf.status} /><Badge>v{wf.version}</Badge>{dirty && <Badge tone="amber">unsaved</Badge>}</div>
          <p className="text-xs text-slate-500">{wf.digital_employee ? `Run by ${wf.digital_employee} · ` : ""}{TRIGGER_TYPES.find((t) => t.value === wf.trigger_type)?.label} trigger{wf.next_run_at ? ` · next run ${fmtDate(wf.next_run_at)}` : ""}</p>
        </div>
        <div className="ml-auto flex flex-wrap gap-2">
          {!readOnly && <Button variant="outline" size="sm" onClick={validate}><CheckCircle2 className="h-4 w-4" />Validate</Button>}
          {!readOnly && <Button variant="outline" size="sm" onClick={save} loading={busy === "save"} disabled={!dirty}><Save className="h-4 w-4" />Save version</Button>}
          {can("workflows.execute") && <Button variant="navy" size="sm" onClick={() => { setInputs(Object.fromEntries((wf.input_params || []).map((p: any) => [p.name, p.default ?? ""]))); setRunOpen(true); }}><Play className="h-4 w-4" />Run now</Button>}
          {!readOnly && (wf.status === "active" ? <Button size="sm" variant="outline" onClick={() => setStatus("paused")}><Pause className="h-4 w-4" />Pause</Button> : <Button size="sm" onClick={() => setStatus("active")}><Zap className="h-4 w-4" />Activate</Button>)}
        </div>
      </div>
      {errors.length > 0 && <div className="border-b border-rose-200 bg-rose-50 px-4 py-2 text-sm text-rose-700"><ShieldAlert className="mr-1 inline h-4 w-4" />{errors.join(" · ")}</div>}
      <div className="flex min-h-0 flex-1">
        {!readOnly && <div className="w-60 shrink-0 border-r border-slate-200 bg-slate-50/70"><Palette catalog={catalog} onAdd={(t) => addNode(t)} /></div>}
        <div className="relative flex-1" ref={wrapper} onDragOver={(e) => { e.preventDefault(); e.dataTransfer.dropEffect = "move"; }} onDrop={onDrop}>
          <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} onNodesChange={(c) => { onNodesChange(c); if (c.some((x) => x.type === "position" || x.type === "remove")) setDirty(true); }}
            onEdgesChange={(c) => { onEdgesChange(c); if (c.some((x) => x.type === "remove")) setDirty(true); }} onConnect={onConnect}
            onNodeClick={(_, n) => { setSelected(n.id); setPanel("step"); }} onPaneClick={() => setSelected(null)} nodesDraggable={!readOnly} nodesConnectable={!readOnly}
            deleteKeyCode={readOnly ? null : ["Backspace", "Delete"]} fitView minZoom={0.2} defaultEdgeOptions={{ type: "smoothstep" }}>
            <Background gap={20} color="#e2e8f0" />
            <Controls />
            <MiniMap pannable zoomable nodeColor={() => "#2F6BFF"} maskColor="rgba(10,21,48,0.06)" />
          </ReactFlow>
        </div>
        <div className="w-[340px] shrink-0 overflow-y-auto border-l border-slate-200 bg-white p-4 scrollbar-thin">
          <div className="mb-4"><Tabs value={sel && panel === "step" ? "step" : panel === "runs" ? "runs" : "settings"} onChange={setPanel}
            tabs={[...(sel ? [{ value: "step", label: "Step" }] : []), { value: "settings", label: <span className="flex items-center gap-1"><Settings2 className="h-3 w-3" />Workflow</span> }, { value: "runs", label: <span className="flex items-center gap-1"><History className="h-3 w-3" />History</span> }]} /></div>
          {sel && panel === "step" && sel.data.spec ? (
            <NodeConfigPanel key={sel.id} node={sel} spec={sel.data.spec} readOnly={readOnly}
              onChange={(data) => { setNodes((ns) => ns.map((n) => (n.id === sel.id ? { ...n, data: { ...data } } : n))); setDirty(true); }}
              onDelete={() => { setNodes((ns) => ns.filter((n) => n.id !== sel.id)); setEdges((es) => es.filter((e) => e.source !== sel.id && e.target !== sel.id)); setSelected(null); setDirty(true); }} />
          ) : panel === "runs" ? (
            <div className="space-y-4">
              <div>
                <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Recent executions</p>
                {(runs?.items || []).length === 0 && <p className="text-sm text-slate-500">No runs yet.</p>}
                {(runs?.items || []).map((x: any) => (
                  <Link key={x.id} href={`/executions/${x.id}`} className="mb-1.5 flex items-center justify-between rounded-lg border border-slate-100 px-3 py-2 text-sm hover:bg-slate-50">
                    <span className="text-slate-600">{timeAgo(x.created_at)} · {x.trigger_type}</span><StatusBadge status={x.status} />
                  </Link>
                ))}
              </div>
              <div>
                <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Versions</p>
                {(versions || []).map((v) => (
                  <div key={v.id} className="mb-1.5 flex items-center justify-between rounded-lg border border-slate-100 px-3 py-2 text-sm">
                    <div><p className="font-medium">v{v.version} <span className="text-xs font-normal text-slate-500">{v.nodes} steps</span></p><p className="text-xs text-slate-500">{v.note || "—"} · {fmtDate(v.created_at)}</p></div>
                    {!readOnly && v.version !== wf.version && <Button size="sm" variant="ghost" onClick={async () => { await api(`/workflows/${id}/versions/${v.id}/restore`, { method: "POST" }); loadedVersion.current = null; reload(); reloadVersions(true); toast(`Restored v${v.version}`); }}>Restore</Button>}
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <WorkflowSettings key={wf.updated_at} wf={wf} readOnly={readOnly} onSaved={() => reload(true)} />
          )}
        </div>
      </div>
      <Modal open={runOpen} onClose={() => setRunOpen(false)} title={`Run ${wf.name}`} footer={<><Button variant="ghost" onClick={() => setRunOpen(false)}>Cancel</Button><Button onClick={run} loading={busy === "run"}><Play className="h-4 w-4" />Run</Button></>}>
        <div className="space-y-3">
          {wf.trigger_type === "email" && <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-800">This workflow normally runs when an email arrives. A manual run has no triggering email: import an .eml under Email Automation to run it end-to-end.</p>}
          {(wf.input_params || []).length === 0 && <p className="text-sm text-slate-500">This workflow has no input parameters.</p>}
          {(wf.input_params || []).map((p: any) => <Field key={p.name} label={p.name}><Input value={inputs[p.name] ?? ""} onChange={(e) => setInputs({ ...inputs, [p.name]: e.target.value })} /></Field>)}
          {dirty && <p className="text-xs text-slate-500">Unsaved changes will be saved as a new version first.</p>}
        </div>
      </Modal>
    </div>
  );
}

export default function DesignerPage() {
  return <ReactFlowProvider><Designer /></ReactFlowProvider>;
}
