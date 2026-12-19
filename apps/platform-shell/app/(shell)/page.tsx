"use client";
import Link from "next/link";
import { AppRow } from "@/components/AppRow";
import { Empty, ErrorLine, Loading, Notice, PageHeader } from "@/components/ui";
import { when } from "@/lib/api";
import { isAdminRole, lookFor } from "@/lib/apps";
import { useApi, useQueryParam } from "@/lib/hooks";
import { useSession } from "@/lib/session";
import type { MyApp } from "@/lib/types";

const APP_NAMES: Record<string, string> = {
  leadpilot: "LeadPilot AI", insight: "NOVARQ Insight", dataforge: "NOVARQ DataForge",
  workforce: "NOVARQ AI Workforce", timemachine: "Time Machine India",
};

function greeting() {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
}

export default function HomePage() {
  const { session } = useSession();
  const { data: apps, error, loading, reload } = useApi<MyApp[]>("/auth/me/apps");
  const denied = useQueryParam("denied");
  const maintenance = useQueryParam("maintenance");
  if (!session) return null;

  const first = (session.user.full_name || session.user.username).split(" ")[0];
  const sorted = [...(apps ?? [])].sort((a, b) => Number(b.favorite) - Number(a.favorite));
  const recent = [...(apps ?? [])].filter((a) => a.last_accessed_at)
    .sort((a, b) => (b.last_accessed_at ?? "").localeCompare(a.last_accessed_at ?? "")).slice(0, 3);

  return (
    <>
      <PageHeader title={`${greeting()}, ${first}`} lead="Open an application below. You stay signed in as you move between them." />

      {denied && (
        <Notice tone="bad">
          You don&apos;t have access to {APP_NAMES[denied] ?? "that application"}.{" "}
          {isAdminRole(session.user.platform_role) ? "You can grant it under Administration." : "Ask an administrator if you need it."}
        </Notice>
      )}
      {maintenance && <Notice tone="warn">{APP_NAMES[maintenance] ?? "That application"} is under maintenance. Try again later.</Notice>}

      {recent.length > 0 && (
        <section aria-labelledby="recent-h" className="mb-10">
          <h2 id="recent-h" className="mb-3 text-[15px] font-semibold text-ink">Pick up where you left off</h2>
          <ul className="flex flex-wrap gap-3">
            {recent.map((a) => (
              <li key={a.slug}>
                <a href={a.path} className="flex items-center gap-3 rounded-md border border-line bg-white py-2 pl-2 pr-4 hover:border-ink/30">
                  <span className="size-8 rounded" style={{ background: lookFor(a.slug).color }} aria-hidden />
                  <span>
                    <span className="block text-sm font-medium text-ink">{a.name}</span>
                    <span className="block text-xs text-muted">{when(a.last_accessed_at)}</span>
                  </span>
                </a>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section aria-labelledby="apps-h">
        <h2 id="apps-h" className="mb-3 text-[15px] font-semibold text-ink">Your applications</h2>
        {loading && !apps ? <Loading /> : <ErrorLine message={error} />}
        {apps && apps.length === 0 && (
          <Empty title="No applications yet">
            {isAdminRole(session.user.platform_role)
              ? <>Give yourself access under <Link className="underline" href="/admin/users">Administration → Users</Link>.</>
              : "An administrator decides which applications you can open. Ask them for access."}
          </Empty>
        )}
        <ul className="space-y-3">
          {sorted.map((a) => <AppRow key={a.slug} app={a} onChange={reload} />)}
        </ul>
      </section>
    </>
  );
}
