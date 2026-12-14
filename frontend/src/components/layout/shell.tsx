"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  LayoutDashboard, Users2, Bot, Workflow, Activity, Mail, FileScan, Plug, KeyRound, ListTodo, ShieldCheck, BarChart3,
  UserCog, CreditCard, Settings, ScrollText, Sparkles, Bell, LogOut, ChevronDown, Menu,
} from "lucide-react";
import { useAuth } from "@/lib/auth";
import { useApi } from "@/lib/hooks";
import { api } from "@/lib/api";
import { cn, timeAgo } from "@/lib/utils";
import { Logo } from "./logo";
import { Loading } from "@/components/ui";

type NavItem = { href: string; label: string; icon: React.ComponentType<{ className?: string }>; perm?: string; badge?: string };
const NAV: { group: string; items: NavItem[] }[] = [
  { group: "Overview", items: [
    { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
    { href: "/workforce", label: "AI Workforce", icon: Users2, perm: "employees.read" },
    { href: "/copilot", label: "AI Copilot", icon: Sparkles, perm: "copilot.use" },
  ] },
  { group: "Automation", items: [
    { href: "/employees", label: "Digital Employees", icon: Bot, perm: "employees.read" },
    { href: "/builder", label: "RPA Bot Builder", icon: Workflow, perm: "workflows.read" },
    { href: "/executions", label: "Execution Monitor", icon: Activity, perm: "executions.read" },
    { href: "/approvals", label: "Approval Centre", icon: ShieldCheck, perm: "approvals.read", badge: "approvals" },
    { href: "/tasks", label: "Tasks", icon: ListTodo, perm: "tasks.read" },
  ] },
  { group: "Intelligence", items: [
    { href: "/emails", label: "Email Automation", icon: Mail, perm: "emails.read" },
    { href: "/documents", label: "Document Intelligence", icon: FileScan, perm: "documents.read" },
    { href: "/reports", label: "Reports & Analytics", icon: BarChart3, perm: "reports.read" },
  ] },
  { group: "Connect", items: [
    { href: "/integrations", label: "Integrations", icon: Plug },
    { href: "/api-management", label: "API Management", icon: KeyRound, perm: "integrations.manage" },
  ] },
  { group: "Administration", items: [
    { href: "/users", label: "Users & Roles", icon: UserCog },
    { href: "/billing", label: "Subscription", icon: CreditCard },
    { href: "/settings", label: "Organisation Settings", icon: Settings },
    { href: "/audit", label: "Audit Logs", icon: ScrollText, perm: "audit.read" },
  ] },
];

function Notifications() {
  const [open, setOpen] = useState(false);
  const { data, reload } = useApi<any[]>("/notifications", { poll: 20000 });
  const unread = (data || []).filter((n) => !n.read).length;
  return (
    <div className="relative">
      <button onClick={() => setOpen(!open)} className="relative rounded-lg p-2 text-slate-500 hover:bg-slate-100">
        <Bell className="h-5 w-5" />
        {unread > 0 && <span className="absolute right-1 top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-rose-500 px-1 text-[10px] font-semibold text-white">{unread}</span>}
      </button>
      {open && (
        <div className="absolute right-0 z-40 mt-2 w-80 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xl">
          <div className="flex items-center justify-between border-b px-4 py-2.5">
            <p className="text-sm font-semibold">Notifications</p>
            <button className="text-xs text-electric-600" onClick={async () => { await api("/notifications/read-all", { method: "POST" }); reload(); }}>Mark all read</button>
          </div>
          <div className="max-h-96 overflow-y-auto scrollbar-thin">
            {(data || []).length === 0 && <p className="px-4 py-6 text-center text-sm text-slate-500">You're all caught up.</p>}
            {(data || []).map((n) => (
              <Link key={n.id} href={n.link || "#"} onClick={() => setOpen(false)} className={cn("block border-b border-slate-50 px-4 py-3 hover:bg-slate-50", !n.read && "bg-electric-50/40")}>
                <p className="text-sm font-medium text-slate-800">{n.title}</p>
                {n.body && <p className="line-clamp-2 text-xs text-slate-500">{n.body}</p>}
                <p className="mt-1 text-[11px] text-slate-400">{timeAgo(n.created_at)}</p>
              </Link>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const { me, loading, logout, can } = useAuth();
  const pathname = usePathname();
  const router = useRouter();
  const [menu, setMenu] = useState(false);
  const [mobile, setMobile] = useState(false);
  const { data: pending } = useApi<any[]>(me && can("approvals.read") ? "/approvals?status=pending" : null, { poll: 15000 });

  useEffect(() => {
    if (!loading && !me) router.replace("/login");
    if (!loading && me && !me.organisation.onboarded && pathname !== "/onboarding") router.replace("/onboarding");
  }, [loading, me, pathname, router]);

  if (loading || !me) return <div className="min-h-screen"><Loading label="Loading workspace" /></div>;
  if (pathname === "/onboarding") return <>{children}</>;

  const sidebar = (
    <aside className="flex h-full w-64 flex-col bg-navy-950 text-slate-300">
      <div className="px-5 py-5"><Logo dark /></div>
      <nav className="flex-1 space-y-5 overflow-y-auto px-3 pb-6 scrollbar-thin">
        {NAV.map((g) => {
          const items = g.items.filter((i) => !i.perm || can(i.perm));
          if (!items.length) return null;
          return (
            <div key={g.group}>
              <p className="px-3 pb-1.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-500">{g.group}</p>
              {items.map((i) => {
                const active = pathname === i.href || pathname.startsWith(i.href + "/") || (i.href === "/builder" && pathname.startsWith("/workflows"));
                return (
                  <Link key={i.href} href={i.href} onClick={() => setMobile(false)} className={cn("group flex items-center gap-3 rounded-lg px-3 py-2 text-[13px] font-medium transition",
                    active ? "bg-electric-500/15 text-white ring-1 ring-inset ring-electric-500/30" : "hover:bg-white/5 hover:text-white")}>
                    <i.icon className={cn("h-4 w-4", active ? "text-electric-400" : "text-slate-500 group-hover:text-slate-300")} />
                    <span className="flex-1">{i.label}</span>
                    {i.badge === "approvals" && (pending?.length || 0) > 0 && <span className="rounded-full bg-amber-400 px-1.5 text-[10px] font-bold text-navy-950">{pending!.length}</span>}
                  </Link>
                );
              })}
            </div>
          );
        })}
      </nav>
      <div className="border-t border-white/5 px-5 py-4 text-xs">
        <p className="font-medium text-slate-200">{me.organisation.name}</p>
        <p className="text-slate-500">{me.organisation.plan_name || "No plan"} plan</p>
      </div>
    </aside>
  );

  return (
    <div className="flex h-screen overflow-hidden">
      <div className="hidden lg:block">{sidebar}</div>
      {mobile && <div className="fixed inset-0 z-40 flex lg:hidden"><div>{sidebar}</div><div className="flex-1 bg-black/40" onClick={() => setMobile(false)} /></div>}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center justify-between border-b border-slate-200 bg-white px-4 lg:px-8">
          <button className="rounded-lg p-2 lg:hidden" onClick={() => setMobile(true)}><Menu className="h-5 w-5" /></button>
          <div className="hidden text-sm text-slate-500 lg:block">{me.organisation.industry} · <span className="capitalize">{me.organisation.org_type}</span> enterprise</div>
          <div className="flex items-center gap-2">
            <Notifications />
            <div className="relative">
              <button onClick={() => setMenu(!menu)} className="flex items-center gap-2 rounded-lg px-2 py-1.5 hover:bg-slate-100">
                <div className="flex h-8 w-8 items-center justify-center rounded-full bg-navy-900 text-xs font-semibold text-white">{me.user.full_name.split(" ").map((x) => x[0]).join("").slice(0, 2)}</div>
                <div className="hidden text-left sm:block"><p className="text-sm font-medium leading-tight">{me.user.full_name}</p><p className="text-[11px] text-slate-500">{me.user.role_name}</p></div>
                <ChevronDown className="h-4 w-4 text-slate-400" />
              </button>
              {menu && (
                <div className="absolute right-0 z-40 mt-2 w-48 rounded-xl border border-slate-200 bg-white p-1 shadow-xl" onMouseLeave={() => setMenu(false)}>
                  <Link href="/settings" className="block rounded-lg px-3 py-2 text-sm hover:bg-slate-50">Settings</Link>
                  <button onClick={logout} className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm text-rose-600 hover:bg-rose-50"><LogOut className="h-4 w-4" /> Sign out</button>
                </div>
              )}
            </div>
          </div>
        </header>
        <main className="flex-1 overflow-y-auto scrollbar-thin"><div className="mx-auto max-w-[1400px] p-4 lg:p-8">{children}</div></main>
      </div>
    </div>
  );
}
