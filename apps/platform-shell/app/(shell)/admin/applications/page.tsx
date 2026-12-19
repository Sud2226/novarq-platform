"use client";
import { useState } from "react";
import { AppMark, ErrorLine, Loading, Notice, PageHeader, StatusBadge } from "@/components/ui";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import type { AdminApp } from "@/lib/types";

function AppSettings({ app, onSaved }: { app: AdminApp; onSaved: (text: string) => void }) {
  const [f, setF] = useState({ name: app.name, description: app.description, visible: app.visible, maintenance: app.maintenance, maintenance_message: app.maintenance_message });
  const [error, setError] = useState<string | null>(null);
  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await api(`/auth/admin/apps/${app.slug}`, { method: "PATCH", body: f });
      onSaved(`${f.name} saved.`);
    } catch (err) {
      setError((err as Error).message);
    }
  };
  return (
    <form onSubmit={save} className="panel p-5">
      <div className="flex flex-wrap items-center gap-3">
        <AppMark slug={app.slug} size={36} />
        <div className="flex-1">
          <h2 className="font-semibold text-ink">{app.name}</h2>
          <p className="text-sm text-muted">{app.path_prefix}/ · {app.users_granted} user{app.users_granted === 1 ? "" : "s"} with access</p>
        </div>
        <StatusBadge status={app.maintenance ? "maintenance" : app.status} />
      </div>
      <div className="mt-5 grid gap-4 sm:grid-cols-2">
        <div>
          <label className="field-label" htmlFor={`n-${app.slug}`}>Display name</label>
          <input id={`n-${app.slug}`} className="field" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
        </div>
        <div>
          <label className="field-label" htmlFor={`d-${app.slug}`}>Description</label>
          <input id={`d-${app.slug}`} className="field" value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} />
        </div>
      </div>
      <div className="mt-4 flex flex-wrap gap-x-8 gap-y-3 text-sm text-ink">
        <label className="flex items-center gap-2"><input type="checkbox" checked={f.visible} onChange={(e) => setF({ ...f, visible: e.target.checked })} /> Show on the launcher</label>
        <label className="flex items-center gap-2"><input type="checkbox" checked={f.maintenance} onChange={(e) => setF({ ...f, maintenance: e.target.checked })} /> Maintenance mode (only its App admins can open it)</label>
      </div>
      {f.maintenance && (
        <div className="mt-4">
          <label className="field-label" htmlFor={`m-${app.slug}`}>Message for users</label>
          <input id={`m-${app.slug}`} className="field" placeholder="For example: Back at 6 pm" value={f.maintenance_message} onChange={(e) => setF({ ...f, maintenance_message: e.target.value })} />
        </div>
      )}
      <ErrorLine message={error} />
      <button type="submit" className="btn-quiet mt-5">Save {f.name}</button>
    </form>
  );
}

export default function AdminApplicationsPage() {
  const { data, error, loading, reload } = useApi<AdminApp[]>("/auth/admin/apps");
  const [saved, setSaved] = useState<string | null>(null);
  return (
    <>
      <PageHeader title="Applications" lead="How each application appears on the launcher, and maintenance mode. Each application keeps its own settings and secrets inside the application." />
      {saved && <Notice tone="ok">{saved}</Notice>}
      {loading && !data ? <Loading /> : <ErrorLine message={error} />}
      <div className="space-y-4">
        {data?.map((a) => <AppSettings key={a.slug} app={a} onSaved={(t) => { setSaved(t); reload(); }} />)}
      </div>
      <p className="mt-6 text-sm text-muted">An application&apos;s web address is fixed by the server configuration, so it is not editable here.</p>
    </>
  );
}
