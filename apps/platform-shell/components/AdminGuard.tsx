"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { isAdminRole } from "@/lib/apps";
import { useSession } from "@/lib/session";
import { Empty } from "./ui";

const TABS = [
  { href: "/admin", label: "Overview" },
  { href: "/admin/users", label: "Users" },
  { href: "/admin/applications", label: "Applications" },
  { href: "/admin/roles", label: "Roles" },
  { href: "/admin/permissions", label: "Permissions" },
  { href: "/admin/integrations", label: "Integrations" },
  { href: "/admin/system-health", label: "System health" },
  { href: "/admin/audit-logs", label: "Audit logs" },
];

/** Hides admin screens from non-admins. The identity service enforces the same rule on every admin call. */
export function AdminGuard({ children }: { children: React.ReactNode }) {
  const { session } = useSession();
  const path = usePathname();
  if (!session) return null;
  if (!isAdminRole(session.user.platform_role)) {
    return <Empty title="Administrators only">Ask a platform administrator if you need to change users or access.</Empty>;
  }
  return (
    <>
      <nav aria-label="Administration" className="-mx-1 mb-8 flex gap-1 overflow-x-auto border-b border-line">
        {TABS.map((t) => {
          const on = t.href === "/admin" ? path === "/admin" : path.startsWith(t.href);
          return (
            <Link key={t.href} href={t.href} aria-current={on ? "page" : undefined}
              className={`-mb-px whitespace-nowrap border-b-2 px-3 py-2.5 text-sm ${on ? "border-ink font-medium text-ink" : "border-transparent text-muted hover:text-ink"}`}>
              {t.label}
            </Link>
          );
        })}
      </nav>
      {children}
    </>
  );
}
