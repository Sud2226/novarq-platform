"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { useAuth } from "@/lib/auth";
import { titleCase } from "@/lib/format";
import { useOnboarding } from "@/lib/onboarding";
import { HelpTour } from "./HelpTour";

type Item = { href: string; label: string; icon: string; hint: string; badge?: "overdue" | "approvals" };
const GROUPS: { title: string; items: Item[] }[] = [
  { title: "Sell", items: [
    { href: "/dashboard", label: "Dashboard", icon: "◧", hint: "Today's numbers, follow-ups and your AI briefing" },
    { href: "/leads", label: "Leads", icon: "◎", hint: "Every enquiry: who, what they need, when to follow up" },
    { href: "/pipeline", label: "Deals pipeline", icon: "▥", hint: "Drag deals across stages from New to Won" },
    { href: "/activities", label: "Tasks & follow-ups", icon: "✓", hint: "Calls, meetings and reminders due today or overdue", badge: "overdue" },
    { href: "/contacts", label: "Contacts", icon: "☺", hint: "Your customers' details in one address book" },
  ] },
  { title: "Assistant", items: [
    { href: "/copilot", label: "AI Copilot", icon: "✦", hint: "Ask questions; approve the changes AI suggests", badge: "approvals" },
  ] },
  { title: "Manage", items: [
    { href: "/reports", label: "Reports & audit", icon: "≡", hint: "Performance, AI usage and a log of every change" },
    { href: "/settings", label: "Team & settings", icon: "⚙", hint: "Invite teammates and set their roles" },
  ] },
];

export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const { user, workspace, workspaces, switchWorkspace, logout, role } = useAuth();
  const { data: ob } = useOnboarding();
  const [open, setOpen] = useState(false);
  const [tour, setTour] = useState(false);

  // Show the tour once, the first time someone signs in on this browser.
  useEffect(() => {
    if (typeof window !== "undefined" && !localStorage.getItem("lp_tour_seen")) {
      setTour(true);
      localStorage.setItem("lp_tour_seen", "1");
    }
  }, []);

  const badge = (b?: Item["badge"]) => {
    const n = b === "overdue" ? ob?.overdue_activities : b === "approvals" ? ob?.pending_approvals : 0;
    if (!n) return null;
    return <span title={b === "overdue" ? `${n} overdue` : `${n} waiting for your approval`} className={`ml-auto rounded-full px-1.5 py-0.5 text-[10px] font-semibold leading-none text-white ${b === "overdue" ? "bg-rose-500" : "bg-amber-500"}`}>{n}</span>;
  };

  return (
    <div className="min-h-screen lg:flex">
      <aside className={`fixed inset-y-0 left-0 z-40 flex w-64 shrink-0 flex-col border-r border-slate-200 bg-white p-3 transition-transform lg:sticky lg:top-0 lg:h-screen lg:translate-x-0 ${open ? "translate-x-0" : "-translate-x-full"}`}>
        <div className="mb-4 flex items-center gap-2 px-2 pt-1">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand-600 text-sm font-bold text-white">LP</div>
          <div className="font-semibold">LeadPilot <span className="text-brand-600">AI</span></div>
        </div>
        {workspaces.length > 1 ? (
          <label className="mb-3 block px-1">
            <span className="mb-1 block text-[11px] font-medium uppercase tracking-wide text-slate-400">Workspace</span>
            <select className="input py-1.5 text-xs" value={workspace?.id || ""} onChange={(e) => switchWorkspace(e.target.value)}>
              {workspaces.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
            </select>
          </label>
        ) : (
          <div className="mb-3 truncate px-3 text-xs text-slate-500" title="Your workspace">{workspace?.name}</div>
        )}
        {ob && ob.completed < ob.total && (
          <Link href="/dashboard#getting-started" onClick={() => setOpen(false)} className="mb-3 block rounded-lg border border-brand-100 bg-brand-50 px-3 py-2 text-xs text-brand-700 hover:border-brand-500">
            <div className="flex justify-between font-medium"><span>Getting started</span><span>{ob.completed}/{ob.total}</span></div>
            <div className="mt-1.5 h-1.5 rounded-full bg-white"><div className="h-1.5 rounded-full bg-brand-600" style={{ width: `${(ob.completed / ob.total) * 100}%` }} /></div>
          </Link>
        )}
        <nav className="flex-1 space-y-3 overflow-y-auto">
          {GROUPS.map((g) => (
            <div key={g.title}>
              <div className="mb-1 px-3 text-[11px] font-medium uppercase tracking-wide text-slate-400">{g.title}</div>
              {g.items.map((n) => {
                const active = path === n.href || path.startsWith(n.href + "/");
                return (
                  <Link key={n.href} href={n.href} onClick={() => setOpen(false)} title={n.hint}
                    className={`flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm ${active ? "bg-brand-50 font-medium text-brand-700" : "text-slate-600 hover:bg-slate-100"}`}>
                    <span className="w-4 text-center" aria-hidden>{n.icon}</span>{n.label}{badge(n.badge)}
                  </Link>
                );
              })}
            </div>
          ))}
        </nav>
        <button className="mb-2 flex items-center gap-2 rounded-lg px-3 py-2 text-sm text-slate-600 hover:bg-slate-100" onClick={() => setTour(true)}>
          <span className="flex h-4 w-4 items-center justify-center rounded-full border border-slate-400 text-[10px]">?</span> How LeadPilot works
        </button>
        <div className="rounded-lg border border-slate-200 p-2.5">
          <div className="truncate text-sm font-medium">{user?.full_name}</div>
          <div className="truncate text-xs text-slate-500">{user?.email}</div>
          <div className="mt-1 flex items-center justify-between">
            <span className="text-xs text-slate-500" title="Your role decides what you can see and change">Role: {role && titleCase(role)}</span>
            <button className="text-xs text-slate-500 hover:text-slate-800" onClick={logout}>Sign out</button>
          </div>
        </div>
      </aside>
      {open && <div className="fixed inset-0 z-30 bg-slate-900/30 lg:hidden" onClick={() => setOpen(false)} />}
      <div className="min-w-0 flex-1">
        <header className="sticky top-0 z-20 flex items-center gap-3 border-b border-slate-200 bg-white/90 px-4 py-2.5 backdrop-blur lg:hidden">
          <button className="btn-ghost px-2" onClick={() => setOpen(true)} aria-label="Open menu">☰ Menu</button>
          <span className="font-semibold">LeadPilot AI</span>
        </header>
        <main className="mx-auto max-w-7xl p-4 lg:p-8">{children}</main>
      </div>
      <HelpTour open={tour} onClose={() => setTour(false)} />
    </div>
  );
}
