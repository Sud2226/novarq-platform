const BASE = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000") + "/api/v1";

type Tokens = { access_token: string; refresh_token: string };

// MVP note: tokens live in localStorage. For production, move the refresh token to an
// httpOnly SameSite cookie set by the API and keep the short-lived access token in memory.
export const tokenStore = {
  get(): Tokens | null {
    if (typeof window === "undefined") return null;
    const raw = localStorage.getItem("lp_tokens");
    return raw ? (JSON.parse(raw) as Tokens) : null;
  },
  set(t: Tokens | null) {
    if (t) localStorage.setItem("lp_tokens", JSON.stringify({ access_token: t.access_token, refresh_token: t.refresh_token }));
    else localStorage.removeItem("lp_tokens");
  },
  workspace(): string | null {
    return typeof window === "undefined" ? null : localStorage.getItem("lp_ws");
  },
  setWorkspace(id: string | null) {
    if (id) localStorage.setItem("lp_ws", id);
    else localStorage.removeItem("lp_ws");
  },
};

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

let refreshing: Promise<boolean> | null = null;
let onAuthLost: (() => void) | null = null;
export const setOnAuthLost = (fn: () => void) => (onAuthLost = fn);

async function refresh(): Promise<boolean> {
  const t = tokenStore.get();
  if (!t) return false;
  const r = await fetch(`${BASE}/auth/refresh`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ refresh_token: t.refresh_token }) });
  if (!r.ok) return false;
  tokenStore.set(await r.json());
  return true;
}

function errorMessage(body: unknown, status: number): string {
  const d = (body as { detail?: unknown })?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d)) return d.map((e: { loc?: string[]; msg?: string }) => `${(e.loc || []).slice(1).join(".")}: ${e.msg}`).join("; ");
  return `Request failed (${status})`;
}

export async function api<T = unknown>(path: string, opts: { method?: string; body?: unknown; form?: FormData; auth?: boolean } = {}): Promise<T> {
  const doFetch = () => {
    const headers: Record<string, string> = {};
    const t = tokenStore.get();
    if (t && opts.auth !== false) headers.Authorization = `Bearer ${t.access_token}`;
    const ws = tokenStore.workspace();
    if (ws) headers["X-Workspace-Id"] = ws;
    if (opts.body !== undefined) headers["Content-Type"] = "application/json";
    return fetch(`${BASE}${path}`, {
      method: opts.method || (opts.body !== undefined || opts.form ? "POST" : "GET"),
      headers,
      body: opts.form ?? (opts.body !== undefined ? JSON.stringify(opts.body) : undefined),
    });
  };
  let r = await doFetch();
  if (r.status === 401 && opts.auth !== false && tokenStore.get()) {
    refreshing = refreshing || refresh().finally(() => setTimeout(() => (refreshing = null), 0));
    if (await refreshing) r = await doFetch();
    else {
      tokenStore.set(null);
      onAuthLost?.();
    }
  }
  if (r.status === 204) return undefined as T;
  const body = await r.json().catch(() => null);
  if (!r.ok) throw new ApiError(r.status, errorMessage(body, r.status));
  return body as T;
}

export const qs = (params: Record<string, string | number | boolean | null | undefined>) => {
  const p = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => v !== undefined && v !== null && v !== "" && p.set(k, String(v)));
  const s = p.toString();
  return s ? `?${s}` : "";
};
