"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { useAuth } from "@/lib/auth";
import { titleCase } from "@/lib/format";

const NAV = [
  { href: "/dashboard", label: "Dashboard", icon: "◧" },
  { href: "/leads", label: "Leads", icon: "◎" },
  { href: "/contacts", label: "Contacts", icon: "☺" },
  { href: "/pipeline", label: "Opportunities", icon: "▥" },
  { href: "/activities", label: "Activities", icon: "✓" },
  { href: "/copilot", label: "AI Copilot", icon: "✦" },
  { href: "/reports", label: "Reports", icon: "≡" },
  { href: "/settings", label: "Settings", icon: "⚙" },
];

export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const { user, workspace, workspaces, switchWorkspace, logout, role } = useAuth();
  const [open, setOpen] = useState(false);
  const nav = (
    <nav className="flex flex-col gap-0.5">
      {NAV.map((n) => {
        const active = path === n.href || path.startsWith(n.href + "/");
        return (
          <Link key={n.href} href={n.href} onClick={() => setOpen(false)}
            className={`flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm ${active ? "bg-brand-50 font-medium text-brand-700" : "text-slate-600 hover:bg-slate-100"}`}>
            <span className="w-4 text-center">{n.icon}</span>{n.label}
          </Link>
        );
      })}
    </nav>
  );
  return (
    <div className="min-h-screen lg:flex">
      <aside className={`fixed inset-y-0 left-0 z-40 w-60 shrink-0 border-r border-slate-200 bg-white p-3 transition-transform lg:static lg:translate-x-0 ${open ? "translate-x-0" : "-translate-x-full"}`}>
        <div className="mb-4 flex items-center gap-2 px-2 pt-1">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand-600 text-sm font-bold text-white">LP</div>
          <div className="font-semibold">LeadPilot <span className="text-brand-600">AI</span></div>
        </div>
        <select className="input mb-3 py-1.5 text-xs" value={workspace?.id || ""} onChange={(e) => switchWorkspace(e.target.value)}>
          {workspaces.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
        </select>
        {nav}
        <div className="absolute bottom-3 left-3 right-3 rounded-lg border border-slate-200 p-2.5">
          <div className="truncate text-sm font-medium">{user?.full_name}</div>
          <div className="truncate text-xs text-slate-500">{user?.email} · {role && titleCase(role)}</div>
          <button className="mt-2 text-xs text-slate-500 hover:text-slate-800" onClick={logout}>Sign out</button>
        </div>
      </aside>
      {open && <div className="fixed inset-0 z-30 bg-slate-900/30 lg:hidden" onClick={() => setOpen(false)} />}
      <div className="min-w-0 flex-1">
        <header className="sticky top-0 z-20 flex items-center gap-3 border-b border-slate-200 bg-white/90 px-4 py-2.5 backdrop-blur lg:hidden">
          <button className="btn-ghost px-2" onClick={() => setOpen(true)} aria-label="Menu">☰</button>
          <span className="font-semibold">LeadPilot AI</span>
        </header>
        <main className="mx-auto max-w-7xl p-4 lg:p-8">{children}</main>
      </div>
    </div>
  );
}
