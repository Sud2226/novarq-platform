"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { isAdminRole, roleLabel } from "@/lib/apps";
import { useSession } from "@/lib/session";
import { AppMark } from "./ui";

const ICONS: Record<string, string> = {
  home: "M3 9.5 10 4l7 5.5V16a1 1 0 0 1-1 1h-3.5v-4.5h-5V17H4a1 1 0 0 1-1-1z",
  apps: "M3.5 3.5h5v5h-5zM11.5 3.5h5v5h-5zM3.5 11.5h5v5h-5zM11.5 11.5h5v5h-5z",
  activity: "M2.5 10h3l2-5 4 10 2-5h4",
  bell: "M10 3a4.5 4.5 0 0 0-4.5 4.5V11L4 13.5h12L14.5 11V7.5A4.5 4.5 0 0 0 10 3zM8.2 16a1.9 1.9 0 0 0 3.6 0",
  star: "M10 2.8l2.2 4.6 5 .7-3.6 3.5.9 5-4.5-2.4-4.5 2.4.9-5L2.8 8.1l5-.7z",
  help: "M10 17.5a7.5 7.5 0 1 0 0-15 7.5 7.5 0 0 0 0 15zM7.8 7.6a2.3 2.3 0 0 1 4.4.9c0 1.5-2.2 1.9-2.2 3.3M10 14.3v.2",
  account: "M10 10a3.3 3.3 0 1 0 0-6.6 3.3 3.3 0 0 0 0 6.6zM3.8 17a6.2 6.2 0 0 1 12.4 0",
  admin: "M10 2.5 3.5 5v4.6c0 3.9 2.7 6.9 6.5 7.9 3.8-1 6.5-4 6.5-7.9V5zM7.3 10l1.9 1.9 3.6-3.8",
  logout: "M8 4H4.5v12H8M12.5 6.5 16 10l-3.5 3.5M16 10H7.5",
};

function Icon({ name }: { name: string }) {
  return (
    <svg viewBox="0 0 20 20" className="size-5 shrink-0" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d={ICONS[name]} />
    </svg>
  );
}

const NAV = [
  { href: "/", label: "Home", icon: "home" },
  { href: "/applications", label: "Applications", icon: "apps" },
  { href: "/activity", label: "Recent activity", icon: "activity" },
  { href: "/notifications", label: "Notifications", icon: "bell" },
  { href: "/favorites", label: "Favourites", icon: "star" },
  { href: "/help", label: "Help centre", icon: "help" },
  { href: "/account", label: "Account settings", icon: "account" },
];

export function Shell({ children }: { children: React.ReactNode }) {
  const { session } = useSession();
  const path = usePathname();
  const [collapsed, setCollapsed] = useState(false);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    try {
      setCollapsed(localStorage.getItem("nvq_sidebar") === "collapsed");
    } catch {
      /* storage unavailable */
    }
  }, []);
  useEffect(() => setOpen(false), [path]);

  const toggle = () => {
    const next = !collapsed;
    setCollapsed(next);
    try {
      localStorage.setItem("nvq_sidebar", next ? "collapsed" : "open");
    } catch {
      /* storage unavailable */
    }
  };

  if (!session) return null;
  const admin = isAdminRole(session.user.platform_role);
  const items = admin ? [...NAV, { href: "/admin", label: "Administration", icon: "admin" }] : NAV;
  const active = (href: string) => (href === "/" ? path === "/" : path === href || path.startsWith(href + "/"));

  const nav = (compact: boolean) => (
    <nav aria-label="Platform" className="flex h-full flex-col">
      <div className={`flex items-center gap-3 px-4 pb-6 pt-5 ${compact ? "justify-center px-0" : ""}`}>
        <span className="inline-flex size-8 items-center justify-center rounded-md bg-white text-[15px] font-bold text-ink">N</span>
        {!compact && <span className="text-[17px] font-semibold tracking-tight text-white">NOVARQ</span>}
      </div>

      <ul className="space-y-0.5 px-2">
        {items.map((it) => (
          <li key={it.href}>
            <Link href={it.href} title={compact ? it.label : undefined} aria-current={active(it.href) ? "page" : undefined}
              className={`flex items-center gap-3 rounded-md px-3 py-2 text-[15px] transition-colors ${compact ? "justify-center" : ""} ${
                active(it.href) ? "bg-white/12 text-white" : "text-white/70 hover:bg-white/6 hover:text-white"}`}>
              <Icon name={it.icon} />
              {!compact && it.label}
            </Link>
          </li>
        ))}
      </ul>

      {session.access.length > 0 && (
        <div className="mt-8 px-2">
          {!compact && <p className="mb-2 px-3 text-sm text-white/50">Switch to</p>}
          <ul className="space-y-0.5">
            {session.access.map((a) => (
              <li key={a.app}>
                <a href={`/${a.app}/`} title={compact ? a.name : undefined}
                  className={`flex items-center gap-3 rounded-md px-3 py-1.5 text-sm text-white/80 hover:bg-white/6 hover:text-white ${compact ? "justify-center px-0" : ""}`}>
                  <AppMark slug={a.app} size={22} />
                  {!compact && <span className="truncate">{a.name.replace("NOVARQ ", "")}</span>}
                </a>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="mt-auto border-t border-white/10 px-2 py-3">
        {!compact && (
          <div className="px-3 pb-2">
            <p className="truncate text-sm font-medium text-white">{session.user.full_name || session.user.username}</p>
            <p className="truncate text-xs text-white/55">{roleLabel(session.user.platform_role)}</p>
          </div>
        )}
        <Link href="/logout" title={compact ? "Sign out" : undefined}
          className={`flex items-center gap-3 rounded-md px-3 py-2 text-[15px] text-white/70 hover:bg-white/6 hover:text-white ${compact ? "justify-center" : ""}`}>
          <Icon name="logout" />
          {!compact && "Sign out"}
        </Link>
      </div>
    </nav>
  );

  return (
    <div className="min-h-screen lg:flex">
      {/* Desktop sidebar */}
      <aside className={`sticky top-0 hidden h-screen shrink-0 bg-ink lg:block ${collapsed ? "w-[72px]" : "w-64"}`}>
        {nav(collapsed)}
        <button type="button" onClick={toggle} aria-label={collapsed ? "Expand the sidebar" : "Collapse the sidebar"}
          className="absolute -right-3 top-6 flex size-6 items-center justify-center rounded-full border border-line bg-white text-muted shadow-sm hover:text-ink">
          <svg viewBox="0 0 20 20" className={`size-3.5 ${collapsed ? "rotate-180" : ""}`} fill="none" stroke="currentColor" strokeWidth="2" aria-hidden>
            <path d="M12 5 7 10l5 5" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </button>
      </aside>

      {/* Mobile top bar and drawer */}
      <div className="sticky top-0 z-30 flex items-center justify-between bg-ink px-4 py-3 lg:hidden">
        <span className="text-[17px] font-semibold text-white">NOVARQ</span>
        <button type="button" onClick={() => setOpen(true)} className="rounded-md p-1.5 text-white hover:bg-white/10" aria-label="Open the menu" aria-expanded={open}>
          <svg viewBox="0 0 20 20" className="size-6" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden>
            <path d="M3 5.5h14M3 10h14M3 14.5h14" strokeLinecap="round" />
          </svg>
        </button>
      </div>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Menu">
          <button type="button" className="absolute inset-0 bg-ink/50" aria-label="Close the menu" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-72 overflow-y-auto bg-ink">{nav(false)}</aside>
        </div>
      )}

      <main className="min-w-0 flex-1 px-5 py-8 sm:px-8 lg:px-12 lg:py-10">
        <div className="mx-auto max-w-5xl">{children}</div>
      </main>
    </div>
  );
}
