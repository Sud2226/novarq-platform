async function req<T>(method: string, url: string, body?: any): Promise<T> {
  const init: RequestInit = { method, headers: {} };
  if (body instanceof FormData) init.body = body;
  else if (body !== undefined) {
    init.body = JSON.stringify(body);
    (init.headers as Record<string, string>)["Content-Type"] = "application/json";
  }
  const r = await fetch(url, init);
  if (!r.ok) {
    let msg = `${r.status} ${r.statusText}`;
    try {
      const j = await r.json();
      msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail ?? j);
    } catch { /* not json */ }
    throw new Error(msg);
  }
  return r.json() as Promise<T>;
}

export const api = {
  get: <T,>(u: string) => req<T>("GET", u),
  post: <T,>(u: string, b?: any) => req<T>("POST", u, b ?? {}),
  put: <T,>(u: string, b: any) => req<T>("PUT", u, b),
  del: <T,>(u: string) => req<T>("DELETE", u),
  upload: <T,>(u: string, files: File[], field = "files", onProgress?: (p: number) => void) =>
    new Promise<T>((resolve, reject) => {
      const fd = new FormData();
      files.forEach((f) => fd.append(field, f));
      const x = new XMLHttpRequest();
      x.open("POST", u);
      x.upload.onprogress = (e) => e.lengthComputable && onProgress?.(e.loaded / e.total);
      x.onload = () => {
        if (x.status >= 200 && x.status < 300) resolve(JSON.parse(x.responseText));
        else {
          try { reject(new Error(JSON.parse(x.responseText).detail)); } catch { reject(new Error(x.statusText)); }
        }
      };
      x.onerror = () => reject(new Error("Network error"));
      x.send(fd);
    }),
};

export const fmtBytes = (n: number) =>
  n < 1024 ? `${n} B` : n < 1048576 ? `${(n / 1024).toFixed(1)} KB` : n < 1073741824 ? `${(n / 1048576).toFixed(1)} MB` : `${(n / 1073741824).toFixed(2)} GB`;
export const fmtNum = (n: number | null | undefined) => (n == null ? "–" : n.toLocaleString("en-IN"));
export const fmtTime = (s: string | null | undefined) => (s ? new Date(s).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" }) : "–");
