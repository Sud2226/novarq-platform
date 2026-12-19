"use client";
import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api";
import { useOnboarding } from "@/lib/onboarding";
import { useToast } from "./Toast";

const STEPS: Record<string, { title: string; why: string; href: string; cta: string }> = {
  lead: { title: "Add your first lead", why: "A lead is anyone who might buy from you. Everything else hangs off it.", href: "/leads?new=1", cta: "Add a lead" },
  activity: { title: "Plan a follow-up", why: "Log a call or set a reminder so nobody slips through the cracks.", href: "/activities?new=1", cta: "Add a task" },
  opportunity: { title: "Create a deal", why: "Turn a promising lead into a deal with a value, then drag it through the pipeline.", href: "/pipeline?new=1", cta: "Create a deal" },
  ai: { title: "Ask the AI copilot", why: "Ask in plain words, like “which leads need attention today?”.", href: "/copilot", cta: "Open copilot" },
  approval: { title: "Approve an AI suggestion", why: "The AI never changes data on its own. You review and approve each change.", href: "/copilot?q=Identify%20leads%20that%20need%20attention%20and%20create%20follow-up%20tasks", cta: "Try it" },
  team: { title: "Invite your team", why: "Add reps and managers. Each person sees only what their role allows.", href: "/settings", cta: "Invite" },
};

/** Dashboard checklist that walks a new workspace through the core actions. */
export function GettingStarted({ empty, onLoaded }: { empty: boolean; onLoaded: () => void }) {
  const { data, refresh } = useOnboarding();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [hidden, setHidden] = useState(() => typeof window !== "undefined" && localStorage.getItem("lp_gs_hidden") === "1");
  if (!data || data.completed === data.total || (hidden && !empty)) return null;

  const loadSample = async () => {
    setBusy(true);
    try {
      await api("/dashboard/sample-data", { method: "POST" });
      toast("Sample data loaded: 5 leads, 4 deals and some follow-ups");
      refresh();
      onLoaded();
    } catch (e) { toast((e as Error).message, "bad"); } finally { setBusy(false); }
  };
  const next = data.steps.find((s) => !s.done);

  return (
    <section id="getting-started" className="card mb-6 overflow-hidden">
      {empty && (
        <div className="bg-gradient-to-r from-brand-600 to-indigo-600 px-6 py-6 text-white">
          <h2 className="text-lg font-semibold">Welcome to LeadPilot 👋</h2>
          <p className="mt-1 max-w-2xl text-sm text-white/85">Your workspace is empty. Add your own leads, import a spreadsheet, or load sample data to explore every feature in under a minute. You can delete samples any time.</p>
          <div className="mt-4 flex flex-wrap gap-2">
            <Link href="/leads?new=1" className="rounded-lg bg-white px-4 py-2 text-sm font-semibold text-brand-700 hover:bg-brand-50">+ Add my first lead</Link>
            <Link href="/leads?import=1" className="rounded-lg border border-white/40 px-4 py-2 text-sm font-medium hover:bg-white/10">Import from CSV</Link>
            <button onClick={loadSample} disabled={busy} className="rounded-lg border border-white/40 px-4 py-2 text-sm font-medium hover:bg-white/10">{busy ? "Loading…" : "Load sample data"}</button>
          </div>
        </div>
      )}
      <div className="p-5">
        <div className="mb-3 flex items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold">Getting started</h2>
            <p className="text-xs text-slate-500">{data.completed} of {data.total} done. Each step takes about a minute.</p>
          </div>
          {!empty && <button className="text-xs text-slate-400 hover:text-slate-600" onClick={() => { localStorage.setItem("lp_gs_hidden", "1"); setHidden(true); }}>Hide</button>}
        </div>
        <div className="mb-4 h-1.5 rounded-full bg-slate-100"><div className="h-1.5 rounded-full bg-brand-500 transition-all" style={{ width: `${(data.completed / data.total) * 100}%` }} /></div>
        <ol className="grid gap-2 md:grid-cols-2 lg:grid-cols-3">
          {data.steps.map((s, i) => {
            const m = STEPS[s.key];
            if (!m) return null;
            const isNext = next?.key === s.key;
            return (
              <li key={s.key} className={`rounded-lg border p-3 ${s.done ? "border-emerald-100 bg-emerald-50/50" : isNext ? "border-brand-500 ring-2 ring-brand-100" : "border-slate-200"}`}>
                <div className="flex items-start gap-2.5">
                  <span className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[11px] font-semibold ${s.done ? "bg-emerald-500 text-white" : "bg-slate-100 text-slate-500"}`}>{s.done ? "✓" : i + 1}</span>
                  <div className="min-w-0">
                    <div className={`text-sm font-medium ${s.done ? "text-slate-500 line-through" : ""}`}>{m.title}</div>
                    {!s.done && <p className="mt-0.5 text-xs text-slate-500">{m.why}</p>}
                    {!s.done && <Link href={m.href} className={`mt-2 inline-block text-xs font-semibold ${isNext ? "text-brand-600" : "text-slate-600"} hover:underline`}>{m.cta} →</Link>}
                  </div>
                </div>
              </li>
            );
          })}
        </ol>
      </div>
    </section>
  );
}
