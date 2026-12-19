"use client";
import { Empty, ErrorLine, Loading, PageHeader } from "@/components/ui";
import { api, when } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import type { Note } from "@/lib/types";

export default function NotificationsPage() {
  const { data, error, loading, reload } = useApi<Note[]>("/auth/me/notifications");
  const markRead = async (id: number) => {
    await api(`/auth/me/notifications/${id}/read`, { method: "POST" });
    reload();
  };
  return (
    <>
      <PageHeader title="Notifications" lead="Messages from your administrators, such as planned maintenance." />
      {loading && !data ? <Loading /> : <ErrorLine message={error} />}
      {data && data.length === 0 && <Empty title="No notifications">You&apos;re all caught up.</Empty>}
      <ul className="space-y-3">
        {data?.map((n) => (
          <li key={n.id} className={`panel px-5 py-4 ${n.read ? "opacity-70" : ""}`}>
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h2 className="font-semibold text-ink">{n.title}</h2>
              <span className="text-sm text-muted">{when(n.created_at)}</span>
            </div>
            {n.body && <p className="mt-1.5 max-w-2xl whitespace-pre-line text-sm leading-relaxed text-slate">{n.body}</p>}
            {!n.read && <button type="button" className="btn-quiet mt-3 px-3 py-1.5" onClick={() => markRead(n.id)}>Mark as read</button>}
          </li>
        ))}
      </ul>
    </>
  );
}
