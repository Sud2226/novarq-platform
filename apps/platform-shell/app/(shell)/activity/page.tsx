"use client";
import { ErrorLine, Loading, PageHeader } from "@/components/ui";
import { when } from "@/lib/api";
import { useApi } from "@/lib/hooks";

const ACTIONS: Record<string, string> = {
  "login.success": "Signed in",
  "login.failure": "Sign-in failed",
  "login.locked": "Account locked after failed sign-ins",
  logout: "Signed out",
  "password.change": "Changed password",
  "profile.update": "Updated profile",
};
const APP_NAMES: Record<string, string> = {
  leadpilot: "LeadPilot AI", insight: "NOVARQ Insight", dataforge: "NOVARQ DataForge",
  workforce: "NOVARQ AI Workforce", timemachine: "Time Machine India",
};

interface Activity {
  events: { at: string; action: string; ip: string }[];
  recent_apps: { app: string; last_accessed_at: string; open_count: number }[];
}

export default function ActivityPage() {
  const { data, error, loading } = useApi<Activity>("/auth/me/activity?limit=100");
  return (
    <>
      <PageHeader title="Recent activity" lead="Your sign-ins and account changes, and the applications you opened most recently." />
      {loading && !data ? <Loading /> : <ErrorLine message={error} />}
      {data && (
        <div className="grid gap-8 lg:grid-cols-[2fr_1fr]">
          <section className="panel overflow-x-auto">
            <table className="w-full">
              <thead className="border-b border-line"><tr><th className="th">What happened</th><th className="th">When</th><th className="th">From</th></tr></thead>
              <tbody className="divide-y divide-line">
                {data.events.map((e, i) => (
                  <tr key={i}>
                    <td className="td text-ink">{ACTIONS[e.action] ?? e.action}</td>
                    <td className="td whitespace-nowrap text-muted">{when(e.at)}</td>
                    <td className="td text-muted">{e.ip || "–"}</td>
                  </tr>
                ))}
                {data.events.length === 0 && <tr><td className="td text-muted" colSpan={3}>Nothing yet.</td></tr>}
              </tbody>
            </table>
          </section>
          <section>
            <h2 className="mb-3 text-[15px] font-semibold text-ink">Applications opened</h2>
            <ul className="panel divide-y divide-line">
              {data.recent_apps.map((a) => (
                <li key={a.app} className="flex items-center justify-between px-4 py-3 text-sm">
                  <a className="font-medium text-ink underline-offset-2 hover:underline" href={`/${a.app}/`}>{APP_NAMES[a.app] ?? a.app}</a>
                  <span className="text-muted">{when(a.last_accessed_at)}</span>
                </li>
              ))}
              {data.recent_apps.length === 0 && <li className="px-4 py-3 text-sm text-muted">None yet.</li>}
            </ul>
          </section>
        </div>
      )}
    </>
  );
}
