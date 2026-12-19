"use client";
import { lookFor } from "@/lib/apps";

export function AppMark({ slug, size = 44 }: { slug: string; size?: number }) {
  const look = lookFor(slug);
  return (
    <span
      aria-hidden
      className="inline-flex shrink-0 items-center justify-center rounded-md font-semibold text-white"
      style={{ background: look.color, width: size, height: size, fontSize: size * 0.4, letterSpacing: "-0.02em" }}
    >
      {look.mark}
    </span>
  );
}

const BADGE: Record<string, { label: string; tone: string }> = {
  operational: { label: "Operational", tone: "text-ok bg-ok/10" },
  degraded: { label: "Degraded", tone: "text-warn bg-warn/10" },
  offline: { label: "Offline", tone: "text-bad bg-bad/10" },
  maintenance: { label: "Maintenance", tone: "text-warn bg-warn/10" },
  deploying: { label: "Deployment in progress", tone: "text-focus bg-focus/10" },
  unknown: { label: "Unknown", tone: "text-muted bg-line/60" },
};

export function StatusBadge({ status }: { status: string }) {
  const b = BADGE[status] ?? BADGE.unknown;
  return <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium ${b.tone}`}>
    <span className="size-1.5 rounded-full bg-current" />{b.label}
  </span>;
}

export function PageHeader({ title, lead, actions }: { title: string; lead?: string; actions?: React.ReactNode }) {
  return (
    <header className="mb-8 flex flex-wrap items-end justify-between gap-4">
      <div className="max-w-2xl">
        <h1 className="text-[28px] font-semibold leading-tight tracking-tight text-ink">{title}</h1>
        {lead && <p className="mt-2 text-[15px] leading-relaxed text-muted">{lead}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </header>
  );
}

export function Notice({ tone = "info", children }: { tone?: "info" | "warn" | "bad" | "ok"; children: React.ReactNode }) {
  const t = { info: "border-focus/30 bg-focus/5", warn: "border-warn/30 bg-warn/5", bad: "border-bad/30 bg-bad/5", ok: "border-ok/30 bg-ok/5" }[tone];
  return <div role={tone === "bad" ? "alert" : "status"} className={`mb-6 rounded-md border px-4 py-3 text-sm text-ink ${t}`}>{children}</div>;
}

export function Empty({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <div className="rounded-lg border border-dashed border-line bg-white px-6 py-10 text-center">
      <p className="font-medium text-ink">{title}</p>
      {children && <div className="mx-auto mt-1.5 max-w-md text-sm text-muted">{children}</div>}
    </div>
  );
}

export function Loading() {
  return <p className="py-10 text-sm text-muted">Loading…</p>;
}

export function ErrorLine({ message }: { message: string | null }) {
  if (!message) return null;
  return <p role="alert" className="mt-3 text-sm text-bad">{message}</p>;
}
