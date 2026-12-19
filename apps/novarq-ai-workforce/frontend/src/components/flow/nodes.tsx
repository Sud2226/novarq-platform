"use client";
import { Handle, Position, type NodeProps } from "@xyflow/react";
import * as Icons from "lucide-react";
import { cn } from "@/lib/utils";

export type CatalogNode = {
  type: string; label: string; category: string; icon: string; description: string;
  fields: { key: string; label: string; type: string; options?: string[]; default?: any; kind?: string }[];
  outputs: string[];
};

const ICONS: Record<string, keyof typeof Icons> = {
  play: "Play", mail: "Mail", paperclip: "Paperclip", tags: "Tags", pen: "PenLine", send: "Send", file: "FileText", scan: "ScanLine",
  text: "Type", braces: "Braces", copy: "Copy", check: "CheckCheck", sheet: "Sheet", database: "Database", sigma: "Sigma", "user-plus": "UserPlus",
  "user-check": "UserCheck", "list-todo": "ListTodo", globe: "Globe", monitor: "Monitor", compass: "Compass", key: "KeyRound", form: "FormInput",
  mouse: "MousePointerClick", list: "List", upload: "Upload", download: "Download", "scan-text": "ScanText", camera: "Camera", x: "X", split: "Split",
  scale: "Scale", repeat: "Repeat", "git-fork": "GitFork", "git-merge": "GitMerge", clock: "Clock", variable: "Variable", sparkles: "Sparkles",
  "shield-check": "ShieldCheck", bell: "Bell", flag: "Flag",
};

export const CATEGORY_STYLE: Record<string, string> = {
  Trigger: "bg-navy-900 text-electric-400", Email: "bg-sky-100 text-sky-700", Documents: "bg-violet-100 text-violet-700", Data: "bg-emerald-100 text-emerald-700",
  Spreadsheets: "bg-green-100 text-green-700", CRM: "bg-pink-100 text-pink-700", Tasks: "bg-orange-100 text-orange-700", Integrations: "bg-indigo-100 text-indigo-700",
  Browser: "bg-cyan-100 text-cyan-700", Logic: "bg-slate-200 text-slate-700", AI: "bg-fuchsia-100 text-fuchsia-700", Human: "bg-amber-100 text-amber-800", Control: "bg-navy-900 text-white",
};

export function NodeIcon({ icon, className }: { icon: string; className?: string }) {
  const C = (Icons as any)[ICONS[icon] || "Box"] as React.ComponentType<{ className?: string }>;
  return <C className={className} />;
}

const STATUS_RING: Record<string, string> = {
  succeeded: "ring-2 ring-emerald-500 border-emerald-500", failed: "ring-2 ring-rose-500 border-rose-500", running: "ring-2 ring-electric-500 border-electric-500 animate-pulse",
  waiting: "ring-2 ring-amber-400 border-amber-400", skipped: "opacity-40", pending: "",
};

const HANDLE_COLOR: Record<string, string> = { true: "#10b981", approved: "#10b981", valid: "#10b981", unique: "#10b981", equal: "#10b981", body: "#8b5cf6",
  false: "#e11d48", rejected: "#e11d48", invalid: "#e11d48", duplicate: "#e11d48", different: "#e11d48", done: "#2F6BFF", error: "#f97316", default: "#2F6BFF" };

export function ActionNode({ data, selected }: NodeProps) {
  const d = data as any;
  const spec: CatalogNode | undefined = d.spec;
  const outputs = spec ? [...spec.outputs] : ["default"];
  if (spec && spec.type !== "end.complete" && spec.type !== "trigger.start" && !outputs.includes("error")) outputs.push("error");
  const status: string | undefined = d.status;
  return (
    <div className={cn("w-[230px] rounded-xl border bg-white shadow-card transition", selected ? "border-electric-500 ring-2 ring-electric-500/30" : "border-slate-200", status && STATUS_RING[status])}>
      {spec?.type !== "trigger.start" && <Handle type="target" position={Position.Top} style={{ background: "#0A1530" }} />}
      <div className="flex items-center gap-2.5 px-3 py-2.5">
        <div className={cn("flex h-8 w-8 shrink-0 items-center justify-center rounded-lg", CATEGORY_STYLE[spec?.category || "Logic"])}><NodeIcon icon={spec?.icon || "x"} className="h-4 w-4" /></div>
        <div className="min-w-0">
          <p className="truncate text-[13px] font-semibold text-slate-900">{d.label || spec?.label}</p>
          <p className="truncate text-[10px] uppercase tracking-wide text-slate-400">{spec?.category} · {spec?.label}</p>
        </div>
        {status && <span className={cn("ml-auto h-2 w-2 shrink-0 rounded-full", { succeeded: "bg-emerald-500", failed: "bg-rose-500", running: "bg-electric-500", waiting: "bg-amber-400", skipped: "bg-slate-300", pending: "bg-slate-200" }[status] || "bg-slate-200")} />}
      </div>
      {outputs.length > 0 && (
        <div className="relative flex h-5 justify-around border-t border-slate-100 px-2">
          {outputs.map((o, i) => (
            <div key={o} className="relative flex flex-1 justify-center">
              <span className="text-[9px] font-medium uppercase tracking-wide" style={{ color: o === "default" ? "#94a3b8" : HANDLE_COLOR[o] }}>{o === "default" ? "" : o}</span>
              <Handle id={o} type="source" position={Position.Bottom} style={{ left: `50%`, background: HANDLE_COLOR[o] || "#2F6BFF" }} />
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export const nodeTypes = { action: ActionNode };

export function toFlow(graph: { nodes: any[]; edges: any[] }, catalog: CatalogNode[], status?: Record<string, string>) {
  const byType = Object.fromEntries(catalog.map((c) => [c.type, c]));
  return {
    nodes: graph.nodes.map((n) => ({ id: n.id, type: "action", position: n.position, data: { nodeType: n.type, label: n.data?.label, config: n.data?.config || {}, spec: byType[n.type], status: status?.[n.id] } })),
    edges: graph.edges.map((e) => edgeStyle({ id: e.id, source: e.source, target: e.target, sourceHandle: e.sourceHandle || "default" })),
  };
}

export function edgeStyle(e: any, edgeStatus?: string) {
  const h = e.sourceHandle || "default";
  const color = HANDLE_COLOR[h] || "#2F6BFF";
  return {
    ...e, type: "smoothstep", label: h !== "default" ? h : undefined, animated: edgeStatus === "fired",
    style: { stroke: edgeStatus === "skipped" ? "#cbd5e1" : color, strokeWidth: 1.8, strokeDasharray: edgeStatus === "skipped" ? "4 4" : undefined },
    labelStyle: { fontSize: 10, fill: color, fontWeight: 600 }, labelBgStyle: { fill: "#fff" },
  };
}

export function fromFlow(nodes: any[], edges: any[]) {
  return {
    nodes: nodes.map((n) => ({ id: n.id, type: n.data.nodeType, position: n.position, data: { label: n.data.label, config: n.data.config || {} } })),
    edges: edges.map((e) => ({ id: e.id, source: e.source, target: e.target, ...(e.sourceHandle && e.sourceHandle !== "default" ? { sourceHandle: e.sourceHandle } : {}) })),
  };
}
