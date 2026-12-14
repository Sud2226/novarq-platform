"use client";
import { useEffect } from "react";
import type { Priority, Stage } from "@/lib/types";
import { titleCase } from "@/lib/format";

const STAGE_COLORS: Record<string, string> = {
  new: "bg-slate-100 text-slate-700", contacted: "bg-sky-100 text-sky-800", qualified: "bg-indigo-100 text-indigo-800",
  proposal: "bg-violet-100 text-violet-800", negotiation: "bg-amber-100 text-amber-800", won: "bg-emerald-100 text-emerald-800",
  lost: "bg-rose-100 text-rose-800",
};
const PRIORITY_COLORS: Record<string, string> = { low: "bg-slate-100 text-slate-600", medium: "bg-amber-50 text-amber-700", high: "bg-rose-50 text-rose-700" };

export function Badge({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ${className}`}>{children}</span>;
}
export const StageBadge = ({ stage }: { stage: Stage | string }) => <Badge className={STAGE_COLORS[stage] || "bg-slate-100"}>{titleCase(stage)}</Badge>;
export const PriorityBadge = ({ p }: { p: Priority | string }) => <Badge className={PRIORITY_COLORS[p]}>{titleCase(p)}</Badge>;

export function ScorePill({ score }: { score: number }) {
  const c = score >= 60 ? "text-emerald-700 bg-emerald-50" : score >= 30 ? "text-amber-700 bg-amber-50" : "text-slate-600 bg-slate-100";
  return <span className={`inline-block w-10 rounded-md py-0.5 text-center text-xs font-semibold ${c}`}>{score}</span>;
}

export function Modal({ open, onClose, title, children, wide }: { open: boolean; onClose: () => void; title: string; children: React.ReactNode; wide?: boolean }) {
  useEffect(() => {
    const h = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-slate-900/40 p-4 pt-[8vh]" onMouseDown={onClose}>
      <div className={`card w-full ${wide ? "max-w-2xl" : "max-w-lg"} p-5`} onMouseDown={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-base font-semibold">{title}</h2>
          <button className="btn-ghost px-2 py-1" onClick={onClose} aria-label="Close">✕</button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function ErrorBox({ error }: { error: string | null }) {
  return error ? <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</div> : null;
}

export function Empty({ children }: { children: React.ReactNode }) {
  return <div className="px-4 py-10 text-center text-sm text-slate-500">{children}</div>;
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: React.ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
        {subtitle && <p className="mt-0.5 text-sm text-slate-500">{subtitle}</p>}
      </div>
      <div className="flex flex-wrap gap-2">{actions}</div>
    </div>
  );
}

export function Help({ text }: { text: string }) {
  return (
    <span className="group relative inline-flex cursor-help align-middle" tabIndex={0} aria-label={text}>
      <span className="flex h-4 w-4 items-center justify-center rounded-full border border-slate-300 text-[10px] font-semibold text-slate-400">?</span>
      <span role="tooltip" className="pointer-events-none absolute bottom-full left-1/2 z-40 mb-1.5 hidden w-56 -translate-x-1/2 rounded-lg bg-slate-900 px-3 py-2 text-xs font-normal normal-case leading-snug tracking-normal text-white shadow-lg group-hover:block group-focus:block">{text}</span>
    </span>
  );
}

export function EmptyState({ icon, title, body, children }: { icon: string; title: string; body: React.ReactNode; children?: React.ReactNode }) {
  return (
    <div className="flex flex-col items-center px-6 py-12 text-center">
      <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-brand-50 text-2xl">{icon}</div>
      <h3 className="text-base font-semibold text-slate-900">{title}</h3>
      <p className="mt-1 max-w-md text-sm text-slate-500">{body}</p>
      {children && <div className="mt-4 flex flex-wrap justify-center gap-2">{children}</div>}
    </div>
  );
}

export function Stat({ label, value, hint, tone, help }: { label: string; value: React.ReactNode; hint?: string; tone?: "warn" | "good"; help?: string }) {
  const c = tone === "warn" ? "text-rose-600" : tone === "good" ? "text-emerald-600" : "text-slate-900";
  return (
    <div className="card p-4">
      <div className="flex items-center gap-1.5 text-xs font-medium text-slate-500">{label}{help && <Help text={help} />}</div>
      <div className={`mt-1 text-2xl font-semibold tabular-nums ${c}`}>{value}</div>
      {hint && <div className="mt-0.5 text-xs text-slate-400">{hint}</div>}
    </div>
  );
}

const at = (days: number, hour = 10) => { const d = new Date(); d.setDate(d.getDate() + days); d.setHours(hour, 0, 0, 0); return d; };
const PRESETS: [string, () => Date][] = [
  ["In 1 hour", () => { const d = new Date(Date.now() + 3600e3); d.setMinutes(0, 0, 0); return d; }],
  ["Tomorrow 10 AM", () => at(1)],
  ["In 3 days", () => at(3)],
  ["Next week", () => at(7)],
];
const local = (d: Date) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);

/** One-tap date chips so people don't have to fight the date picker. */
export function DuePresets({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return (
    <div className="mt-1.5 flex flex-wrap gap-1">
      {PRESETS.map(([label, fn]) => {
        const v = local(fn());
        return <button key={label} type="button" onClick={() => onChange(v)} className={`rounded-full px-2 py-0.5 text-[11px] ${value === v ? "bg-brand-600 text-white" : "bg-slate-100 text-slate-600 hover:bg-slate-200"}`}>{label}</button>;
      })}
      {value && <button type="button" onClick={() => onChange("")} className="rounded-full px-2 py-0.5 text-[11px] text-slate-400 hover:text-slate-600">Clear</button>}
    </div>
  );
}
