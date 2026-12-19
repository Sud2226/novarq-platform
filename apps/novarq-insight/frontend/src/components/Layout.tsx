import {
  Bot,
  Boxes,
  Cable,
  ChevronDown,
  Database,
  FileBarChart,
  LayoutDashboard,
  LogOut,
  Menu,
  Network,
  Settings,
  ShieldCheck,
  Table2,
  Workflow,
  X,
  Gauge,
} from "lucide-react";
import { useState, type ReactNode } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../lib/auth";
import { cn } from "./ui";

export const NAV = [
  { to: "/", label: "Overview", icon: Gauge, end: true },
  { to: "/dashboards", label: "Dashboards", icon: LayoutDashboard },
  { to: "/reports", label: "Reports", icon: FileBarChart },
  { to: "/data-sources", label: "Data Sources", icon: Database },
  { to: "/workspace", label: "Data Workspace", icon: Table2 },
  { to: "/modelling", label: "Data Modelling", icon: Network },
  { to: "/ai", label: "AI Insights", icon: Bot },
  { to: "/automation", label: "Automation", icon: Workflow },
  { to: "/marketplace", label: "Integration Marketplace", icon: Boxes },
  { to: "/admin", label: "Administration", icon: ShieldCheck },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function Logo({ dark = true }: { dark?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <img src={`${import.meta.env.BASE_URL}logo.svg`} alt="" className="size-8" />
      <div className="leading-tight">
        <div className={cn("text-[15px] font-bold tracking-[0.14em]", dark ? "text-white" : "text-navy-900")}>NOVARQ</div>
        <div className={cn("text-[10px] font-semibold tracking-[0.32em]", dark ? "text-brand-500" : "text-brand-600")}>INSIGHT</div>
      </div>
    </div>
  );
}

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { user, logout } = useAuth();
  const [menu, setMenu] = useState(false);
  return (
    <div className="flex h-full flex-col bg-navy-900 text-slate-300">
      <div className="px-5 py-5">
        <Logo />
      </div>
      <nav className="flex-1 space-y-0.5 overflow-y-auto px-3 scrollbar-thin">
        {NAV.map((n) => (
          <NavLink
            key={n.to}
            to={n.to}
            end={n.end}
            onClick={onNavigate}
            className={({ isActive }) =>
              cn(
                "flex items-center gap-3 rounded-lg px-3 py-2 text-[13.5px] font-medium transition",
                isActive ? "bg-brand-600 text-white shadow-sm" : "text-slate-300 hover:bg-white/5 hover:text-white",
              )
            }
          >
            <n.icon className="size-4 shrink-0" />
            {n.label}
          </NavLink>
        ))}
      </nav>
      <div className="relative border-t border-white/10 p-3">
        <button onClick={() => setMenu((m) => !m)} className="flex w-full items-center gap-3 rounded-lg p-2 text-left hover:bg-white/5">
          <div className="flex size-8 items-center justify-center rounded-full bg-brand-600 text-sm font-semibold text-white">{(user?.full_name || user?.email || "?")[0].toUpperCase()}</div>
          <div className="min-w-0 flex-1">
            <div className="truncate text-sm font-medium text-white">{user?.full_name || user?.email}</div>
            <div className="truncate text-xs text-slate-400">
              {user?.organization.name} · {user?.role}
            </div>
          </div>
          <ChevronDown className="size-4 text-slate-400" />
        </button>
        {menu && (
          <div className="absolute bottom-full left-3 right-3 mb-1 rounded-lg bg-white p-1 text-slate-700 shadow-xl">
            <div className="truncate px-3 py-2 text-xs text-slate-500">{user?.email}</div>
            <button onClick={logout} className="flex w-full items-center gap-2 rounded-md px-3 py-2 text-sm hover:bg-slate-100">
              <LogOut className="size-4" /> Sign out
            </button>
          </div>
        )}
      </div>
    </div>
  );
}

export function AppLayout() {
  const [open, setOpen] = useState(false);
  const loc = useLocation();
  const fullBleed = /^\/dashboards\/[^/]+/.test(loc.pathname);
  return (
    <div className="flex h-full">
      <aside className="hidden w-64 shrink-0 lg:block">
        <div className="fixed inset-y-0 w-64">
          <Sidebar />
        </div>
      </aside>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-navy-950/60" onClick={() => setOpen(false)} />
          <div className="absolute inset-y-0 left-0 w-72">
            <Sidebar onNavigate={() => setOpen(false)} />
          </div>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-slate-200 bg-white/90 px-4 backdrop-blur lg:hidden">
          <button onClick={() => setOpen(true)} className="rounded-md p-1.5 hover:bg-slate-100" aria-label="Open navigation">
            {open ? <X className="size-5" /> : <Menu className="size-5" />}
          </button>
          <Logo dark={false} />
        </header>
        <main className={cn("flex-1", fullBleed ? "" : "mx-auto w-full max-w-[1400px] p-4 sm:p-6 lg:p-8")}>
          <Outlet />
        </main>
      </div>
    </div>
  );
}

export function AuthShell({ children }: { children: ReactNode }) {
  return (
    <div className="grid min-h-full lg:grid-cols-2">
      <div className="relative hidden flex-col justify-between overflow-hidden bg-navy-900 p-12 text-white lg:flex">
        <div className="absolute -right-32 -top-32 size-96 rounded-full bg-brand-600/20 blur-3xl" />
        <div className="absolute -bottom-40 -left-20 size-96 rounded-full bg-sky-500/10 blur-3xl" />
        <Logo />
        <div className="relative">
          <h1 className="text-4xl font-semibold leading-tight tracking-tight">
            Connect Data.
            <br />
            Discover Intelligence.
            <br />
            <span className="text-brand-500">Drive Decisions.</span>
          </h1>
          <p className="mt-5 max-w-md text-slate-300">
            Upload spreadsheets, track every change across versions and build interactive dashboards with drag and drop. No code required.
          </p>
          <div className="mt-8 grid max-w-md grid-cols-3 gap-3 text-sm">
            {[
              ["Versioned", "datasets"],
              ["Drag & drop", "dashboards"],
              ["Financial-year", "analytics"],
            ].map(([a, b]) => (
              <div key={a} className="rounded-xl border border-white/10 bg-white/5 p-3">
                <div className="font-semibold">{a}</div>
                <div className="text-slate-400">{b}</div>
              </div>
            ))}
          </div>
        </div>
        <div className="relative flex items-center gap-2 text-xs text-slate-400">
          <Cable className="size-3.5" /> Enterprise-grade BI for organisations of every size
        </div>
      </div>
      <div className="flex items-center justify-center p-6">
        <div className="w-full max-w-sm">
          <div className="mb-8 lg:hidden">
            <Logo dark={false} />
          </div>
          {children}
        </div>
      </div>
    </div>
  );
}
