import type { Level, PlatformRole } from "./types";

// Each app's identity on the platform: its colour, its two-letter mark, and what it is for.
export const APP_LOOK: Record<string, { mark: string; color: string; tagline: string }> = {
  leadpilot: { mark: "Lp", color: "var(--color-app-leadpilot)", tagline: "Leads, pipeline and follow-ups, with an AI copilot that asks before it acts." },
  insight: { mark: "In", color: "var(--color-app-insight)", tagline: "Upload Excel or CSV, keep every version, and build dashboards from it." },
  dataforge: { mark: "Df", color: "var(--color-app-dataforge)", tagline: "Consolidate, validate and reconcile files with reusable templates." },
  workforce: { mark: "Wf", color: "var(--color-app-workforce)", tagline: "Digital employees for email, documents and portals, with approvals." },
  timemachine: { mark: "Tm", color: "var(--color-app-timemachine)", tagline: "Research, render and publish nostalgia Reels to Instagram." },
};
export const lookFor = (slug: string) => APP_LOOK[slug] ?? { mark: slug.slice(0, 2), color: "var(--color-ink)", tagline: "" };

export const LEVELS: { value: Level; label: string; hint: string }[] = [
  { value: "read_only", label: "Read-only", hint: "Can view and export. Changes are blocked." },
  { value: "standard", label: "Standard", hint: "Everyday use of the app." },
  { value: "manager", label: "Manager", hint: "Sees the team's work as well as their own." },
  { value: "admin", label: "App admin", hint: "Manages the app's own settings and users." },
];
export const levelLabel = (l: string | null | undefined) => LEVELS.find((x) => x.value === l)?.label ?? "No access";

export const ROLES: { value: PlatformRole; label: string; hint: string }[] = [
  { value: "super_admin", label: "Super Administrator", hint: "Everything, in every app, including other administrators." },
  { value: "platform_admin", label: "Platform Administrator", hint: "Users, access, applications and audit logs. No app data unless granted." },
  { value: "app_admin", label: "Application Administrator", hint: "Usually given App admin access to the apps they look after." },
  { value: "manager", label: "Manager", hint: "Usually given Manager access to their team's apps." },
  { value: "standard", label: "Standard User", hint: "Usually given Standard access." },
  { value: "read_only", label: "Read-only User", hint: "Usually given Read-only access." },
];
export const roleLabel = (r: string) => ROLES.find((x) => x.value === r)?.label ?? r;
export const isAdminRole = (r: string) => r === "super_admin" || r === "platform_admin";
