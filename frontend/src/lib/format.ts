const SYMBOLS: Record<string, string> = { INR: "₹", USD: "$", EUR: "€", GBP: "£", AED: "AED ", SGD: "S$" };

let currency = "INR";
export const setCurrency = (c: string) => (currency = c || "INR");
export const currencySymbol = () => SYMBOLS[currency] ?? `${currency} `;

/** Compact number: Indian lakh/crore when the org uses INR, K/M/B otherwise. */
export function compact(n: number): string {
  const a = Math.abs(n);
  if (currency === "INR") {
    if (a >= 1e7) return `${trim(n / 1e7)} Cr`;
    if (a >= 1e5) return `${trim(n / 1e5)} L`;
    if (a >= 1e3) return `${trim(n / 1e3)}K`;
  } else {
    if (a >= 1e9) return `${trim(n / 1e9)}B`;
    if (a >= 1e6) return `${trim(n / 1e6)}M`;
    if (a >= 1e3) return `${trim(n / 1e3)}K`;
  }
  return trim(n);
}

function trim(n: number) {
  return Number(n.toFixed(Math.abs(n) >= 100 ? 0 : Math.abs(n) >= 10 ? 1 : 2)).toLocaleString(currency === "INR" ? "en-IN" : "en-US");
}

export function fmtNumber(v: unknown, kind: "number" | "currency" | "percent" = "number", full = false): string {
  if (v === null || v === undefined || v === "") return "–";
  const n = typeof v === "number" ? v : Number(v);
  if (Number.isNaN(n)) return String(v);
  if (kind === "percent") return `${(n * 100).toFixed(1)}%`;
  const body = full ? n.toLocaleString(currency === "INR" ? "en-IN" : "en-US", { maximumFractionDigits: 2 }) : compact(n);
  return kind === "currency" ? `${currencySymbol()}${body}` : body;
}

export function fmtCell(v: unknown, type?: string): string {
  if (v === null || v === undefined) return "–";
  if (type === "date" && typeof v === "string") return fmtDate(v);
  if (typeof v === "number") return v.toLocaleString(currency === "INR" ? "en-IN" : "en-US", { maximumFractionDigits: 2 });
  if (typeof v === "boolean") return v ? "Yes" : "No";
  return String(v);
}

export function fmtDate(v?: string | null, withTime = false): string {
  if (!v) return "–";
  const d = new Date(v);
  if (Number.isNaN(d.getTime())) return v;
  return d.toLocaleString("en-GB", { day: "2-digit", month: "short", year: "numeric", ...(withTime ? { hour: "2-digit", minute: "2-digit" } : {}) });
}

export function timeAgo(v?: string | null): string {
  if (!v) return "never";
  const s = (Date.now() - new Date(v).getTime()) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  if (s < 86400 * 30) return `${Math.floor(s / 86400)} d ago`;
  return fmtDate(v);
}

export const bytes = (n: number) => (n > 1e6 ? `${(n / 1e6).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1e3))} KB`);
