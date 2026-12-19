export const money = (v: number | string | null | undefined) => (v === null || v === undefined || v === "" ? "—" : "₹" + Math.round(Number(v)).toLocaleString("en-IN"));
export const when = (s: string | null | undefined) => (s ? new Date(s).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "—");
export const overdue = (s: string | null | undefined) => !!s && new Date(s).getTime() < Date.now();
export const cap = (s: string) => (s === "whatsapp" ? "WhatsApp" : s.charAt(0).toUpperCase() + s.slice(1).replace(/_/g, " "));
