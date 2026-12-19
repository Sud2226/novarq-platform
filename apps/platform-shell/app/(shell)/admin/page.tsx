"use client";
import Link from "next/link";
import { AppMark, PageHeader, StatusBadge } from "@/components/ui";
import { useApi } from "@/lib/hooks";
import type { AdminUser } from "@/lib/types";

interface Health { checked_at: string; apps: { slug: string; name: string; badge: string }[] }

export default function AdminOverview() {
  const users = useApi<AdminUser[]>("/auth/admin/users");
  const health = useApi<Health>("/auth/admin/health");
  const active = users.data?.filter((u) => u.status === "active").length ?? 0;
  const pending = users.data?.filter((u) => u.must_change_password).length ?? 0;

  return (
    <>
      <PageHeader title="Administration" lead="Users, access to each application, and the platform's health." />
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="panel p-6">
          <h2 className="text-[17px] font-semibold text-ink">Users</h2>
          <p className="mt-3 text-[32px] font-semibold leading-none text-ink">{users.data ? active : "–"}</p>
          <p className="mt-1.5 text-sm text-muted">
            active accounts{pending ? `, ${pending} still to set their own password` : ""}
          </p>
          <div className="mt-5 flex gap-2">
            <Link href="/admin/users" className="btn-primary">Manage users</Link>
            <Link href="/admin/users?new=1" className="btn-quiet">Add a user</Link>
          </div>
        </section>
        <section className="panel p-6">
          <div className="flex items-baseline justify-between">
            <h2 className="text-[17px] font-semibold text-ink">Applications</h2>
            <Link href="/admin/system-health" className="text-sm text-muted underline-offset-2 hover:text-ink hover:underline">System health</Link>
          </div>
          <ul className="mt-4 space-y-2.5">
            {health.data?.apps.map((a) => (
              <li key={a.slug} className="flex items-center gap-3 text-sm">
                <AppMark slug={a.slug} size={26} />
                <span className="flex-1 text-ink">{a.name}</span>
                <StatusBadge status={a.badge} />
              </li>
            ))}
            {!health.data && <li className="text-sm text-muted">{health.error ?? "Checking…"}</li>}
          </ul>
        </section>
      </div>
    </>
  );
}
