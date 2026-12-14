import { Logo } from "@/components/layout/logo";
import { Bot, FileScan, Workflow, ShieldCheck } from "lucide-react";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  const points = [
    { icon: Bot, t: "Digital employees", d: "Deploy bots that read email, process documents and update your systems." },
    { icon: FileScan, t: "Document intelligence", d: "OCR invoices and bills, validate GSTIN and totals, review uncertain fields." },
    { icon: Workflow, t: "Visual automation", d: "Drag-and-drop workflows with conditions, loops, retries and schedules." },
    { icon: ShieldCheck, t: "Governed by design", d: "Approval policies, audit trails and tenant isolation on every action." },
  ];
  return (
    <div className="grid min-h-screen lg:grid-cols-[1.1fr_1fr]">
      <div className="relative hidden overflow-hidden bg-navy-950 p-12 text-white lg:flex lg:flex-col lg:justify-between">
        <div className="pointer-events-none absolute -right-40 -top-40 h-[520px] w-[520px] rounded-full bg-electric-500/20 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-40 -left-20 h-[420px] w-[420px] rounded-full bg-electric-700/20 blur-3xl" />
        <Logo dark size="lg" />
        <div className="relative max-w-lg">
          <h1 className="text-4xl font-semibold leading-tight tracking-tight">Automate Work.<br />Empower People.<br /><span className="text-electric-400">Scale Businesses.</span></h1>
          <p className="mt-4 text-slate-300">The AI workforce platform for micro, small and medium enterprises.</p>
          <div className="mt-10 grid gap-5">
            {points.map((p) => (
              <div key={p.t} className="flex gap-3">
                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-white/5 ring-1 ring-white/10"><p.icon className="h-4 w-4 text-electric-400" /></div>
                <div><p className="text-sm font-medium">{p.t}</p><p className="text-sm text-slate-400">{p.d}</p></div>
              </div>
            ))}
          </div>
        </div>
        <p className="relative text-xs text-slate-500">© {new Date().getFullYear()} NOVARQ</p>
      </div>
      <div className="flex items-center justify-center bg-white p-6">
        <div className="w-full max-w-sm">
          <div className="mb-8 lg:hidden"><Logo /></div>
          {children}
        </div>
      </div>
    </div>
  );
}
