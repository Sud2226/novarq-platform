import { storage } from "./storage";

// Same REST API as the web app. On a physical device, set EXPO_PUBLIC_API_URL to your
// computer's LAN address (e.g. http://192.168.1.20:8000), not localhost.
export const API_URL = (process.env.EXPO_PUBLIC_API_URL || "http://localhost:8000") + "/api/v1";

type Tokens = { access_token: string; refresh_token: string };
let tokens: Tokens | null = null;
let workspaceId: string | null = null;
let onAuthLost: (() => void) | null = null;

export const session = {
  async load() {
    const raw = await storage.get("lp_tokens");
    tokens = raw ? JSON.parse(raw) : null;
    workspaceId = await storage.get("lp_ws");
    return tokens;
  },
  async setTokens(t: Tokens | null) {
    tokens = t ? { access_token: t.access_token, refresh_token: t.refresh_token } : null;
    await storage.set("lp_tokens", tokens ? JSON.stringify(tokens) : null);
  },
  async setWorkspace(id: string | null) {
    workspaceId = id;
    await storage.set("lp_ws", id);
  },
  get tokens() { return tokens; },
  get workspace() { return workspaceId; },
  onAuthLost(fn: () => void) { onAuthLost = fn; },
};

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

async function refresh(): Promise<boolean> {
  if (!tokens) return false;
  const r = await fetch(`${API_URL}/auth/refresh`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ refresh_token: tokens.refresh_token }) });
  if (!r.ok) return false;
  await session.setTokens(await r.json());
  return true;
}

let refreshing: Promise<boolean> | null = null;

export async function api<T = unknown>(path: string, opts: { method?: string; body?: unknown; auth?: boolean } = {}): Promise<T> {
  const go = () => {
    const headers: Record<string, string> = { Accept: "application/json" };
    if (tokens && opts.auth !== false) headers.Authorization = `Bearer ${tokens.access_token}`;
    if (workspaceId) headers["X-Workspace-Id"] = workspaceId;
    if (opts.body !== undefined) headers["Content-Type"] = "application/json";
    return fetch(`${API_URL}${path}`, { method: opts.method || (opts.body !== undefined ? "POST" : "GET"), headers, body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined });
  };
  let r: Response;
  try {
    r = await go();
  } catch {
    throw new ApiError(0, `Can't reach the server at ${API_URL}. Check EXPO_PUBLIC_API_URL.`);
  }
  if (r.status === 401 && tokens && opts.auth !== false) {
    refreshing = refreshing || refresh().finally(() => setTimeout(() => (refreshing = null), 0));
    if (await refreshing) r = await go();
    else { await session.setTokens(null); onAuthLost?.(); }
  }
  if (r.status === 204) return undefined as T;
  const body = await r.json().catch(() => null);
  if (!r.ok) {
    const d = body?.detail;
    throw new ApiError(r.status, typeof d === "string" ? d : Array.isArray(d) ? d.map((e: { msg: string }) => e.msg).join("; ") : `Request failed (${r.status})`);
  }
  return body as T;
}
