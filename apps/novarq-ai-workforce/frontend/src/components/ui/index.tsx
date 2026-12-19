"use client";
import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { Slot } from "@radix-ui/react-slot";
import { Loader2, X, Inbox } from "lucide-react";
import { cn } from "@/lib/utils";

/* ------------------------------------------------------------------ Button */
const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-lg text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-electric-500/40 disabled:pointer-events-none disabled:opacity-50",
  {
    variants: {
      variant: {
        default: "bg-electric-500 text-white hover:bg-electric-600 shadow-sm",
        navy: "bg-navy-900 text-white hover:bg-navy-800",
        outline: "border border-slate-200 bg-white hover:bg-slate-50 text-slate-800",
        ghost: "hover:bg-slate-100 text-slate-700",
        danger: "bg-rose-600 text-white hover:bg-rose-700",
        success: "bg-emerald-600 text-white hover:bg-emerald-700",
        link: "text-electric-600 underline-offset-4 hover:underline px-0",
      },
      size: { default: "h-9 px-4", sm: "h-8 px-3 text-xs", lg: "h-11 px-6 text-base", icon: "h-9 w-9" },
    },
    defaultVariants: { variant: "default", size: "default" },
  }
);

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement>, VariantProps<typeof buttonVariants> {
  asChild?: boolean;
  loading?: boolean;
}
export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(({ className, variant, size, asChild, loading, children, disabled, ...props }, ref) => {
  const Comp = asChild ? Slot : "button";
  return (
    <Comp className={cn(buttonVariants({ variant, size }), className)} ref={ref} disabled={disabled || loading} {...props}>
      {asChild ? children : (<>{loading && <Loader2 className="h-4 w-4 animate-spin" />}{children}</>)}
    </Comp>
  );
});
Button.displayName = "Button";

/* ------------------------------------------------------------------ Card */
export function Card({ className, ...p }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("rounded-xl border border-slate-200/80 bg-white shadow-card", className)} {...p} />;
}
export function CardHeader({ title, description, action, className }: { title: React.ReactNode; description?: React.ReactNode; action?: React.ReactNode; className?: string }) {
  return (
    <div className={cn("flex items-start justify-between gap-4 border-b border-slate-100 px-5 py-4", className)}>
      <div>
        <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
        {description && <p className="mt-0.5 text-xs text-slate-500">{description}</p>}
      </div>
      {action}
    </div>
  );
}
export function CardBody({ className, ...p }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("p-5", className)} {...p} />;
}

/* ------------------------------------------------------------------ Badge */
const tones: Record<string, string> = {
  gray: "bg-slate-100 text-slate-700 ring-slate-200",
  blue: "bg-electric-50 text-electric-700 ring-electric-200",
  green: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  red: "bg-rose-50 text-rose-700 ring-rose-200",
  amber: "bg-amber-50 text-amber-800 ring-amber-200",
  violet: "bg-violet-50 text-violet-700 ring-violet-200",
  navy: "bg-navy-900 text-white ring-navy-900",
};
export function Badge({ tone = "gray", className, children }: { tone?: keyof typeof tones | string; className?: string; children: React.ReactNode }) {
  return <span className={cn("inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium ring-1 ring-inset", tones[tone] || tones.gray, className)}>{children}</span>;
}

const STATUS_TONE: Record<string, string> = {
  active: "green", succeeded: "green", approved: "green", processed: "blue", reviewed: "green", connected: "green", done: "green", sent: "green", posted: "green",
  running: "blue", queued: "blue", in_progress: "blue", processing: "blue", new: "blue", open: "blue", pending_test: "amber",
  waiting_approval: "amber", pending: "amber", paused: "amber", draft: "gray", pending_approval: "amber", retrying: "amber",
  failed: "red", rejected: "red", error: "red", inactive: "gray", cancelled: "gray", skipped: "gray", archived: "gray", not_configured: "gray",
};
export function StatusBadge({ status }: { status?: string | null }) {
  if (!status) return <Badge>—</Badge>;
  const tone = STATUS_TONE[status] || "gray";
  return (
    <Badge tone={tone}>
      {(status === "running" || status === "queued") && <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-electric-500" />}
      {status.replace(/_/g, " ")}
    </Badge>
  );
}

/* ------------------------------------------------------------------ Form controls */
export const Input = React.forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(({ className, ...p }, ref) => (
  <input ref={ref} className={cn("h-9 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm placeholder:text-slate-400 focus:border-electric-500 focus:outline-none focus:ring-2 focus:ring-electric-500/20 disabled:bg-slate-50", className)} {...p} />
));
Input.displayName = "Input";

export const Textarea = React.forwardRef<HTMLTextAreaElement, React.TextareaHTMLAttributes<HTMLTextAreaElement>>(({ className, ...p }, ref) => (
  <textarea ref={ref} className={cn("min-h-[80px] w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm placeholder:text-slate-400 focus:border-electric-500 focus:outline-none focus:ring-2 focus:ring-electric-500/20", className)} {...p} />
));
Textarea.displayName = "Textarea";

export function Select({ className, options, value, onChange, placeholder, ...p }: Omit<React.SelectHTMLAttributes<HTMLSelectElement>, "onChange"> & { options: (string | { value: string; label: string })[]; onChange: (v: string) => void; placeholder?: string }) {
  return (
    <select value={value ?? ""} onChange={(e) => onChange(e.target.value)} className={cn("h-9 w-full rounded-lg border border-slate-200 bg-white px-2.5 text-sm focus:border-electric-500 focus:outline-none focus:ring-2 focus:ring-electric-500/20", className)} {...p}>
      {placeholder !== undefined && <option value="">{placeholder}</option>}
      {options.map((o) => {
        const v = typeof o === "string" ? o : o.value;
        const l = typeof o === "string" ? o || "—" : o.label;
        return <option key={v} value={v}>{l}</option>;
      })}
    </select>
  );
}

export function Label({ children, hint, className }: { children: React.ReactNode; hint?: string; className?: string }) {
  return (
    <label className={cn("mb-1.5 block text-xs font-medium text-slate-700", className)}>
      {children}
      {hint && <span className="ml-1 font-normal text-slate-400">{hint}</span>}
    </label>
  );
}

export function Field({ label, hint, children, className }: { label: string; hint?: string; children: React.ReactNode; className?: string }) {
  return (
    <div className={className}>
      <Label hint={hint}>{label}</Label>
      {children}
    </div>
  );
}

export function Switch({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label?: React.ReactNode }) {
  return (
    <button type="button" onClick={() => onChange(!checked)} className="inline-flex items-center gap-2 text-sm">
      <span className={cn("relative inline-flex h-5 w-9 items-center rounded-full transition", checked ? "bg-electric-500" : "bg-slate-300")}>
        <span className={cn("inline-block h-4 w-4 transform rounded-full bg-white shadow transition", checked ? "translate-x-4" : "translate-x-0.5")} />
      </span>
      {label}
    </button>
  );
}

/* ------------------------------------------------------------------ Table */
export function Table({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <div className={cn("overflow-x-auto scrollbar-thin", className)}>
      <table className="w-full text-left text-sm">{children}</table>
    </div>
  );
}
export function Th({ children, className }: { children?: React.ReactNode; className?: string }) {
  return <th className={cn("whitespace-nowrap border-b border-slate-100 bg-slate-50/60 px-4 py-2.5 text-[11px] font-semibold uppercase tracking-wide text-slate-500", className)}>{children}</th>;
}
export function Td({ children, className, ...p }: React.TdHTMLAttributes<HTMLTableCellElement>) {
  return <td className={cn("border-b border-slate-100 px-4 py-3 align-middle text-slate-700", className)} {...p}>{children}</td>;
}

/* ------------------------------------------------------------------ Modal */
export function Modal({ open, onClose, title, children, footer, wide }: { open: boolean; onClose: () => void; title: string; children: React.ReactNode; footer?: React.ReactNode; wide?: boolean }) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-navy-950/50 p-4 backdrop-blur-sm" onMouseDown={onClose}>
      <div className={cn("max-h-[90vh] w-full overflow-hidden rounded-2xl bg-white shadow-2xl", wide ? "max-w-3xl" : "max-w-lg")} onMouseDown={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
          <h3 className="font-semibold text-slate-900">{title}</h3>
          <button onClick={onClose} className="rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"><X className="h-4 w-4" /></button>
        </div>
        <div className="max-h-[65vh] overflow-y-auto px-5 py-4 scrollbar-thin">{children}</div>
        {footer && <div className="flex justify-end gap-2 border-t border-slate-100 bg-slate-50/50 px-5 py-3">{footer}</div>}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ Layout helpers */
export function PageHeader({ title, description, actions, icon }: { title: string; description?: string; actions?: React.ReactNode; icon?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="flex items-center gap-3">
        {icon && <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-navy-900 text-electric-400">{icon}</div>}
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-navy-900">{title}</h1>
          {description && <p className="mt-0.5 text-sm text-slate-500">{description}</p>}
        </div>
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Empty({ title, description, action, icon }: { title: string; description?: string; action?: React.ReactNode; icon?: React.ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-14 text-center">
      <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-slate-100 text-slate-400">{icon || <Inbox className="h-5 w-5" />}</div>
      <p className="text-sm font-medium text-slate-800">{title}</p>
      {description && <p className="mt-1 max-w-md text-sm text-slate-500">{description}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function Spinner({ className }: { className?: string }) {
  return <Loader2 className={cn("h-5 w-5 animate-spin text-electric-500", className)} />;
}

export function Loading({ label = "Loading" }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-2 py-16 text-sm text-slate-500">
      <Spinner /> {label}…
    </div>
  );
}

export function ErrorBox({ message }: { message?: string | null }) {
  if (!message) return null;
  return <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">{message}</div>;
}

export function Notice({ children, tone = "blue" }: { children: React.ReactNode; tone?: "blue" | "amber" }) {
  return <div className={cn("rounded-lg border px-3 py-2 text-sm", tone === "blue" ? "border-electric-200 bg-electric-50 text-electric-700" : "border-amber-200 bg-amber-50 text-amber-800")}>{children}</div>;
}

export function Tabs({ tabs, value, onChange }: { tabs: { value: string; label: React.ReactNode }[]; value: string; onChange: (v: string) => void }) {
  return (
    <div className="inline-flex rounded-lg bg-slate-100 p-1">
      {tabs.map((t) => (
        <button key={t.value} onClick={() => onChange(t.value)} className={cn("rounded-md px-3 py-1.5 text-xs font-medium transition", value === t.value ? "bg-white text-navy-900 shadow-sm" : "text-slate-500 hover:text-slate-800")}>
          {t.label}
        </button>
      ))}
    </div>
  );
}

export function Stat({ label, value, icon, hint, tone = "blue" }: { label: string; value: React.ReactNode; icon?: React.ReactNode; hint?: React.ReactNode; tone?: "blue" | "green" | "red" | "amber" | "navy" | "violet" }) {
  const ring: Record<string, string> = {
    blue: "bg-electric-50 text-electric-600", green: "bg-emerald-50 text-emerald-600", red: "bg-rose-50 text-rose-600",
    amber: "bg-amber-50 text-amber-600", navy: "bg-navy-900 text-electric-400", violet: "bg-violet-50 text-violet-600",
  };
  return (
    <Card className="p-4">
      <div className="flex items-start justify-between">
        <p className="text-xs font-medium text-slate-500">{label}</p>
        {icon && <div className={cn("flex h-8 w-8 items-center justify-center rounded-lg", ring[tone])}>{icon}</div>}
      </div>
      <p className="mt-2 text-2xl font-semibold tracking-tight text-navy-900">{value}</p>
      {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
    </Card>
  );
}

/* ------------------------------------------------------------------ Toasts */
type Toast = { id: number; text: string; tone: "ok" | "err" };
const ToastCtx = React.createContext<(text: string, tone?: "ok" | "err") => void>(() => {});
export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [items, setItems] = React.useState<Toast[]>([]);
  const push = React.useCallback((text: string, tone: "ok" | "err" = "ok") => {
    const id = Date.now() + Math.random();
    setItems((x) => [...x, { id, text, tone }]);
    setTimeout(() => setItems((x) => x.filter((t) => t.id !== id)), 4500);
  }, []);
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="fixed bottom-4 right-4 z-[60] flex flex-col gap-2">
        {items.map((t) => (
          <div key={t.id} className={cn("max-w-sm rounded-lg px-4 py-3 text-sm text-white shadow-lg", t.tone === "ok" ? "bg-navy-900" : "bg-rose-600")}>{t.text}</div>
        ))}
      </div>
    </ToastCtx.Provider>
  );
}
export const useToast = () => React.useContext(ToastCtx);

/* ------------------------------------------------------------------ Avatar */
const AV: Record<string, string> = {
  "bot-blue": "from-electric-500 to-electric-700", "bot-cyan": "from-cyan-400 to-sky-600", "bot-indigo": "from-indigo-500 to-indigo-700",
  "bot-violet": "from-violet-500 to-purple-700", "bot-emerald": "from-emerald-400 to-teal-600", "bot-amber": "from-amber-400 to-orange-600",
  "bot-rose": "from-rose-400 to-pink-600", "bot-slate": "from-slate-500 to-slate-700", "bot-teal": "from-teal-400 to-cyan-700", "bot-sky": "from-sky-400 to-blue-600",
};
export const AVATARS = Object.keys(AV);
export function BotAvatar({ name, avatar, size = 40 }: { name: string; avatar?: string; size?: number }) {
  const initials = name.split(/\s+/).map((w) => w[0]).join("").slice(0, 2).toUpperCase();
  return (
    <div style={{ width: size, height: size }} className={cn("flex shrink-0 items-center justify-center rounded-xl bg-gradient-to-br font-semibold text-white shadow-sm", AV[avatar || "bot-blue"] || AV["bot-blue"])}>
      <span style={{ fontSize: size * 0.36 }}>{initials}</span>
    </div>
  );
}
