"use client";
import "@xyflow/react/dist/style.css";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useMemo, useState } from "react";
import { Background, Controls, ReactFlow, ReactFlowProvider } from "@xyflow/react";
import { ArrowLeft, RotateCcw, XCircle } from "lucide-react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Card, CardHeader, Loading, StatusBadge, useToast } from "@/components/ui";
import { CatalogNode, edgeStyle, nodeTypes, toFlow } from "@/components/flow/nodes";
import { cn, fmtDate, ms, titleCase } from "@/lib/utils";

function Json({ v }: { v: any }) {
  return <pre className="max-h-72 overflow-auto rounded-lg bg-navy-950 p-3 text-[11px] leading-relaxed text-slate-200 scrollbar-thin">{JSON.stringify(v, null, 2)}</pre>;
}

export default function ExecutionDetail() {
  const { id } = useParams<{ id: string }>();
  const { data: x, reload } = useApi<any>(`/executions/${id}`, { poll: 2500 });
  const { data: catalog } = useApi<CatalogNode[]>("/catalog/nodes");
  const [sel, setSel] = useState<string | null>(null);
  const { can } = useAuth();
  const toast = useToast();
  const flow = useMemo(() => {
    if (!x || !catalog) return null;
    const g = toFlow(x.graph, catalog, x.node_status);
    g.edges = g.edges.map((e: any) => edgeStyle(e, x.edge_status?.[e.id]));
    return g;
  }, [x, catalog]);
  if (!x || !flow) return <Loading />;
  const logs = (x.logs as any[]).filter((l) => !sel || l.node_key === sel);
  const active = ["queued", "running", "waiting_approval"].includes(x.status);
  return (
    <div>
      <div className="mb-5 flex flex-wrap items-center gap-3">
        <Link href="/executions" className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100"><ArrowLeft className="h-4 w-4" /></Link>
        <div className="flex-1">
          <div className="flex items-center gap-2"><h1 className="text-xl font-semibold text-navy-900">{x.workflow}</h1><StatusBadge status={x.status} /><Badge>v{x.version}</Badge></div>
          <p className="text-sm text-slate-500">{titleCase(x.trigger_type)} trigger · started {fmtDate(x.started_at || x.created_at)} · duration {ms(x.duration_ms)} · <span className="font-mono text-xs">{x.id}</span></p>
        </div>
        <Link href={`/workflows/${x.workflow_id}`} className="text-sm text-electric-600">Open workflow</Link>
        {can("workflows.execute") && active && <Button variant="outline" onClick={async () => { await api(`/executions/${id}/cancel`, { method: "POST" }); reload(); }}><XCircle className="h-4 w-4" />Cancel</Button>}
        {can("workflows.execute") && !active && <Button variant="outline" onClick={async () => { try { const r = await api(`/executions/${id}/retry`, { method: "POST" }); toast("Re-run started"); window.location.href = `/executions/${r.id}`; } catch (e: any) { toast(e.message, "err"); } }}><RotateCcw className="h-4 w-4" />Re-run</Button>}
      </div>
      {x.error && <div className="mb-4 rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700"><b>Error:</b> {x.error}</div>}
      {x.status === "waiting_approval" && (
        <div className="mb-4 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
          Waiting for human approval. {x.approvals.filter((a: any) => a.status === "pending").map((a: any) => <Link key={a.id} href="/approvals" className="font-medium underline">{a.title}</Link>)}
        </div>
      )}
      <div className="grid gap-6 xl:grid-cols-5">
        <Card className="h-[620px] overflow-hidden xl:col-span-3">
          <ReactFlowProvider>
            <ReactFlow nodes={flow.nodes} edges={flow.edges} nodeTypes={nodeTypes} fitView nodesDraggable={false} nodesConnectable={false} onNodeClick={(_, n) => setSel(sel === n.id ? null : n.id)} onPaneClick={() => setSel(null)} minZoom={0.2}>
              <Background gap={20} color="#e2e8f0" /><Controls showInteractive={false} />
            </ReactFlow>
          </ReactFlowProvider>
        </Card>
        <div className="space-y-4 xl:col-span-2">
          <Card>
            <CardHeader title={sel ? `Step: ${sel}` : "Execution log"} description={sel ? "Click the step again to show all logs" : "Click a step on the canvas to filter"} />
            <div className="max-h-[400px] overflow-y-auto scrollbar-thin">
              {logs.map((l) => (
                <details key={l.id} className="border-b border-slate-100 px-4 py-2.5 text-sm">
                  <summary className="flex cursor-pointer list-none items-start gap-2">
                    <span className={cn("mt-1.5 h-2 w-2 shrink-0 rounded-full", { error: "bg-rose-500", warn: "bg-amber-400", info: "bg-electric-500" }[l.level as string] || "bg-slate-300")} />
                    <div className="min-w-0 flex-1">
                      <p className="text-slate-800">{l.node_key && <span className="mr-1 font-mono text-xs text-slate-500">[{l.node_key}]</span>}{l.message}</p>
                      <p className="text-[11px] text-slate-400">{new Date(l.created_at).toLocaleTimeString()}{l.attempt > 1 ? ` · attempt ${l.attempt}` : ""}{l.duration_ms != null ? ` · ${ms(l.duration_ms)}` : ""}</p>
                    </div>
                    {l.status && <StatusBadge status={l.status} />}
                  </summary>
                  {l.data && Object.keys(l.data).length > 0 && <div className="mt-2"><Json v={l.data} /></div>}
                </details>
              ))}
            </div>
          </Card>
          {sel && x.node_outputs?.[sel] && <Card><CardHeader title="Step output" /><div className="p-4"><Json v={x.node_outputs[sel]} /></div></Card>}
          {!sel && Object.keys(x.outputs || {}).length > 0 && <Card><CardHeader title="Workflow outputs" /><div className="p-4"><Json v={x.outputs} /></div></Card>}
          {!sel && <Card><CardHeader title="Trigger payload" /><div className="p-4"><Json v={x.trigger_payload} /></div></Card>}
        </div>
      </div>
    </div>
  );
}
