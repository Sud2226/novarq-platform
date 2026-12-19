import { ReactNode, useEffect, useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, Loader2, XCircle } from "lucide-react";

export function Page({ title, subtitle, actions, children }: { title: string; subtitle?: string; actions?: ReactNode; children: ReactNode }) {
  return (
    <div className="p-6 max-w-[1600px] mx-auto">
      <div className="flex items-end justify-between mb-5 gap-4">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">{title}</h1>
          {subtitle && <p className="text-sm text-slate-500 mt-0.5">{subtitle}</p>}
        </div>
        <div className="flex gap-2">{actions}</div>
      </div>
      {children}
    </div>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const map: Record<string, string> = {
    ready: "bg-emerald-50 text-emerald-700", succeeded: "bg-emerald-50 text-emerald-700",
    failed: "bg-red-50 text-red-700", cancelled: "bg-slate-100 text-slate-600",
    running: "bg-blue-50 text-blue-700", processing: "bg-blue-50 text-blue-700",
    queued: "bg-amber-50 text-amber-700", pending: "bg-amber-50 text-amber-700",
  };
  const icon = ["ready", "succeeded"].includes(status) ? <CheckCircle2 size={12} className="mr-1" />
    : status === "failed" ? <XCircle size={12} className="mr-1" />
    : ["running", "processing", "queued", "pending"].includes(status) ? <Loader2 size={12} className="mr-1 animate-spin" /> : null;
  return <span className={`badge ${map[status] ?? "bg-slate-100 text-slate-600"}`}>{icon}{status}</span>;
}

export function ErrorBox({ error }: { error: string | null | undefined }) {
  if (!error) return null;
  return (
    <div className="flex gap-2 items-start rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800 my-2">
      <AlertTriangle size={16} className="mt-0.5 shrink-0" /> <span className="whitespace-pre-wrap">{error}</span>
    </div>
  );
}

export function Warn({ children }: { children: ReactNode }) {
  return (
    <div className="flex gap-2 items-start rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900 my-2">
      <AlertTriangle size={16} className="mt-0.5 shrink-0" /> <span>{children}</span>
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="text-center text-slate-500 py-12 text-sm">{children}</div>;
}

export function Progress({ value }: { value: number }) {
  return (
    <div className="h-1.5 w-full rounded-full bg-slate-200 overflow-hidden">
      <div className="h-full bg-accent transition-all" style={{ width: `${Math.round(value * 100)}%` }} />
    </div>
  );
}

/** Poll `fn` every `ms` while `active` is true. */
export function usePoll(fn: () => void, ms: number, active: boolean) {
  const ref = useRef(fn);
  ref.current = fn;
  useEffect(() => {
    if (!active) return;
    const t = setInterval(() => ref.current(), ms);
    return () => clearInterval(t);
  }, [ms, active]);
}

export function useLoad<T>(fn: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const reload = () => {
    setLoading(true);
    return fn().then((d) => { setData(d); setError(null); }).catch((e) => setError(String(e.message ?? e))).finally(() => setLoading(false));
  };
  useEffect(() => { reload(); }, deps); // eslint-disable-line react-hooks/exhaustive-deps
  return { data, error, loading, reload, setData };
}

export function Kpi({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <div className="card px-4 py-3">
      <div className="label">{label}</div>
      <div className="text-2xl font-semibold text-slate-900 mt-1 tabular-nums">{value}</div>
      {hint && <div className="text-xs text-slate-500 mt-0.5">{hint}</div>}
    </div>
  );
}

export function TypeChip({ t, semantic }: { t: string; semantic?: string | null }) {
  return (
    <span className="inline-flex gap-1">
      <span className="badge bg-slate-100 text-slate-600 font-mono">{t}</span>
      {semantic && <span className="badge bg-sky-50 text-sky-700">{semantic.replace("_", " ")}</span>}
    </span>
  );
}
