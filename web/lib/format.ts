export const money = (v: number | string | null | undefined) =>
  v === null || v === undefined || v === "" ? "—" : "₹" + Number(v).toLocaleString("en-IN", { maximumFractionDigits: 0 });

export const dateTime = (s: string | null | undefined) =>
  s ? new Date(s).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "—";

export const date = (s: string | null | undefined) => (s ? new Date(s).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : "—");

export const isOverdue = (s: string | null | undefined) => !!s && new Date(s).getTime() < Date.now();

export const toLocalInput = (s: string | null | undefined) => {
  if (!s) return "";
  const d = new Date(s);
  const off = d.getTimezoneOffset();
  return new Date(d.getTime() - off * 60000).toISOString().slice(0, 16);
};

export const fromLocalInput = (s: string) => (s ? new Date(s).toISOString() : null);

export const titleCase = (s: string) => s.charAt(0).toUpperCase() + s.slice(1).replace(/_/g, " ");
