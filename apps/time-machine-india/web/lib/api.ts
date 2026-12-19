"use client";

import { useCallback, useEffect, useRef, useState } from "react";

// "same-origin" (production behind Caddy) -> relative URLs like /api/...; unset -> local dev API.
const RAW_API = process.env.NEXT_PUBLIC_API_URL;
export const API = (RAW_API === undefined ? "http://localhost:8000" : RAW_API === "same-origin" ? "" : RAW_API).replace(/\/$/, "");
// Set (e.g. "/login") only on the NOVARQ platform, where sign-in belongs to the platform, not the studio.
const PLATFORM_LOGIN = process.env.NEXT_PUBLIC_PLATFORM_LOGIN || "";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export function getToken(): string {
  if (typeof window === "undefined") return "";
  return localStorage.getItem("tm_token") ?? "";
}

type Opts = Omit<RequestInit, "body"> & { json?: unknown; body?: BodyInit };

export async function api<T = any>(path: string, opts: Opts = {}): Promise<T> {
  const headers: Record<string, string> = { ...((opts.headers as Record<string, string>) ?? {}) };
  let body = opts.body;
  if (opts.json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(opts.json);
  }
  const t = getToken();
  if (t) headers["Authorization"] = `Bearer ${t}`;
  const res = await fetch(`${API}${path}`, { ...opts, headers, body, cache: "no-store" });
  // On the NOVARQ platform an expired sign-in comes back as 401 from the gateway: go to the platform sign-in.
  if (res.status === 401 && PLATFORM_LOGIN && typeof window !== "undefined") {
    window.location.assign(`${PLATFORM_LOGIN}?next=${encodeURIComponent(window.location.pathname + window.location.search)}`);
    throw new ApiError(401, "Signed out. Taking you to sign in…");
  }
  if (!res.ok) {
    let detail: unknown = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {}
    const msg =
      typeof detail === "string"
        ? detail
        : (detail as any)?.errors
          ? (detail as any).errors.join("\n")
          : JSON.stringify(detail);
    throw new ApiError(res.status, msg);
  }
  return res.json();
}

/** Fetch + optional polling. Polling pauses while `pollWhile` returns false. */
export function useApi<T = any>(path: string | null, opts: { poll?: number; pollWhile?: (d: T | undefined) => boolean } = {}) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState<string>("");
  const [loading, setLoading] = useState<boolean>(!!path);
  const ref = useRef(opts);
  ref.current = opts;
  const load = useCallback(async () => {
    if (!path) return;
    try {
      const d = await api<T>(path);
      setData(d);
      setError("");
    } catch (e: any) {
      setError(e.message ?? String(e));
    } finally {
      setLoading(false);
    }
  }, [path]);
  useEffect(() => {
    load();
  }, [load]);
  useEffect(() => {
    if (!opts.poll) return;
    const id = setInterval(() => {
      const w = ref.current.pollWhile;
      if (!w || w(data)) load();
    }, opts.poll);
    return () => clearInterval(id);
  }, [opts.poll, load, data]);
  return { data, error, loading, reload: load, setData };
}

export function fmtDate(iso?: string | null, withTime = true) {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleString("en-IN", {
    timeZone: "Asia/Kolkata",
    day: "2-digit",
    month: "short",
    year: "numeric",
    ...(withTime ? { hour: "2-digit", minute: "2-digit" } : {}),
  });
}

export function fmtNum(n?: number | null) {
  if (n === null || n === undefined) return "—";
  return new Intl.NumberFormat("en-IN").format(n);
}
