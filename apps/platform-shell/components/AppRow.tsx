"use client";
import { api, when } from "@/lib/api";
import { levelLabel, lookFor } from "@/lib/apps";
import type { MyApp } from "@/lib/types";
import { AppMark, StatusBadge } from "./ui";

/** One application on the launcher: a wide plate in the app's own colour, opened as a full page. */
export function AppRow({ app, onChange }: { app: MyApp; onChange?: () => void }) {
  const look = lookFor(app.slug);
  const closed = app.status === "maintenance" && app.level !== "admin";
  const toggleFavorite = async () => {
    await api(`/auth/me/favorites/${app.slug}`, { method: app.favorite ? "DELETE" : "PUT" });
    onChange?.();
  };
  return (
    <li className="group relative flex flex-col gap-4 overflow-hidden rounded-lg border border-line bg-white p-5 pl-6 sm:flex-row sm:items-center">
      <span aria-hidden className="absolute inset-y-0 left-0 w-1.5" style={{ background: look.color }} />
      <AppMark slug={app.slug} size={52} />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <h2 className="text-lg font-semibold text-ink">{app.name}</h2>
          <StatusBadge status={app.status} />
        </div>
        <p className="mt-1 max-w-xl text-sm leading-relaxed text-muted">{look.tagline}</p>
        <p className="mt-2 text-xs text-muted">
          Your access: <span className="font-medium text-ink">{levelLabel(app.level)}</span>
          <span className="mx-2 text-line">|</span>
          Last opened: <span className="text-ink">{when(app.last_accessed_at)}</span>
        </p>
      </div>
      <div className="flex shrink-0 items-center gap-2">
        <button type="button" onClick={toggleFavorite} className="btn-quiet px-2.5" aria-pressed={app.favorite}
          title={app.favorite ? "Remove from favourites" : "Add to favourites"}>
          <svg viewBox="0 0 20 20" className="size-4" aria-hidden fill={app.favorite ? "currentColor" : "none"} stroke="currentColor" strokeWidth="1.5">
            <path d="M10 2.8l2.2 4.6 5 .7-3.6 3.5.9 5-4.5-2.4-4.5 2.4.9-5L2.8 8.1l5-.7z" strokeLinejoin="round" />
          </svg>
          <span className="sr-only">{app.favorite ? "Remove from favourites" : "Add to favourites"}</span>
        </button>
        {closed ? (
          <span className="btn-quiet cursor-not-allowed opacity-60">Under maintenance</span>
        ) : (
          <a href={app.path} className="btn text-white" style={{ background: look.color }}>Open {app.name.replace("NOVARQ ", "")}</a>
        )}
      </div>
    </li>
  );
}
