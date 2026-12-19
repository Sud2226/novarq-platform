const BASE = import.meta.env.VITE_API_URL || "";
const TOKEN_KEY = "novarq.token";

/** Set at build time when Insight runs behind the NOVARQ platform: its sign-in page (e.g. "/login"). */
export const PLATFORM_LOGIN: string = import.meta.env.VITE_PLATFORM_LOGIN || "";
export const ON_PLATFORM = PLATFORM_LOGIN !== "";

/** Leave Insight for the platform's sign-in page, coming back to this page afterwards. */
export function goToPlatformLogin(): void {
  const next = window.location.pathname + window.location.search;
  window.location.assign(`${PLATFORM_LOGIN}?next=${encodeURIComponent(next)}`);
}

// On the platform the token lives only in memory: every page load gets a fresh one from the platform sign-in,
// and nothing is left in localStorage, which all apps on the one domain share.
let memoryToken: string | null = null;

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export const tokenStore = ON_PLATFORM
  ? {
      get: () => memoryToken,
      set: (t: string) => {
        memoryToken = t;
      },
      clear: () => {
        memoryToken = null;
      },
    }
  : {
      get: () => localStorage.getItem(TOKEN_KEY),
      set: (t: string) => localStorage.setItem(TOKEN_KEY, t),
      clear: () => localStorage.removeItem(TOKEN_KEY),
    };

async function parseError(res: Response): Promise<ApiError> {
  let msg = `Request failed (${res.status})`;
  try {
    const body = await res.json();
    if (typeof body.detail === "string") msg = body.detail;
    else if (Array.isArray(body.detail))
      msg = body.detail.map((d: { loc?: string[]; msg: string }) => `${(d.loc || []).slice(1).join(".")}: ${d.msg}`).join("; ");
  } catch {
    /* not json */
  }
  if (res.status === 401 && tokenStore.get()) {
    tokenStore.clear();
    window.dispatchEvent(new Event("novarq:logout"));
  }
  return new ApiError(res.status, msg);
}

function headers(extra?: HeadersInit): HeadersInit {
  const t = tokenStore.get();
  return { ...(t ? { Authorization: `Bearer ${t}` } : {}), ...(extra || {}) };
}

export async function api<T = unknown>(path: string, opts: { method?: string; body?: unknown; form?: FormData } = {}): Promise<T> {
  const res = await fetch(BASE + path, {
    method: opts.method || (opts.body || opts.form ? "POST" : "GET"),
    headers: headers(opts.form ? undefined : { "Content-Type": "application/json" }),
    body: opts.form ? opts.form : opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
  });
  if (!res.ok) throw await parseError(res);
  if (res.status === 204) return undefined as T;
  return res.json();
}

/** Upload with progress reporting (XHR, since fetch has no upload progress). */
export function uploadFile<T>(path: string, file: File, onProgress?: (pct: number) => void): Promise<T> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", BASE + path);
    const t = tokenStore.get();
    if (t) xhr.setRequestHeader("Authorization", `Bearer ${t}`);
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress?.(Math.round((e.loaded / e.total) * 100));
    xhr.onload = () => {
      let body: { detail?: string } = {};
      try {
        body = JSON.parse(xhr.responseText);
      } catch {
        /* ignore */
      }
      if (xhr.status >= 200 && xhr.status < 300) resolve(body as T);
      else reject(new ApiError(xhr.status, typeof body.detail === "string" ? body.detail : `Upload failed (${xhr.status})`));
    };
    xhr.onerror = () => reject(new ApiError(0, "Network error during upload"));
    const fd = new FormData();
    fd.append("file", file);
    xhr.send(fd);
  });
}

export async function download(path: string, opts: { method?: string; body?: unknown } = {}): Promise<void> {
  const res = await fetch(BASE + path, {
    method: opts.method || (opts.body ? "POST" : "GET"),
    headers: headers({ "Content-Type": "application/json" }),
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });
  if (!res.ok) throw await parseError(res);
  const blob = await res.blob();
  const cd = res.headers.get("Content-Disposition") || "";
  const name = /filename="?([^"]+)"?/.exec(cd)?.[1] || "export";
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
