/** Where to go after signing in. Only same-site paths are allowed, so a crafted link can't send people elsewhere. */
export function safeNext(raw: string | null | undefined, fallback = "/"): string {
  if (!raw || !raw.startsWith("/") || raw.startsWith("//") || raw.startsWith("/\\")) return fallback;
  if (raw.startsWith("/login") || raw.startsWith("/logout")) return fallback;
  return raw;
}

/** App paths are served by other applications, so they need a full page load, not client navigation. */
export function isAppPath(path: string): boolean {
  return /^\/(leadpilot|insight|dataforge|workforce|timemachine)(\/|$)/.test(path);
}

export function go(path: string, router: { replace: (p: string) => void }) {
  if (isAppPath(path)) window.location.assign(path);
  else router.replace(path);
}
