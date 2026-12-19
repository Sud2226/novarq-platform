"use client";
import { AppMark } from "./ui";
import { LEVELS } from "@/lib/apps";
import type { Level } from "@/lib/types";

export const APPS: [string, string][] = [
  ["leadpilot", "LeadPilot AI"],
  ["insight", "NOVARQ Insight"],
  ["dataforge", "NOVARQ DataForge"],
  ["workforce", "NOVARQ AI Workforce"],
  ["timemachine", "Time Machine India"],
];

export type Grants = Record<string, Level | null>;

/** One row per application: choose No access or a level. */
export function GrantsEditor({ value, onChange, disabled }: { value: Grants; onChange: (g: Grants) => void; disabled?: boolean }) {
  return (
    <ul className="divide-y divide-line rounded-md border border-line">
      {APPS.map(([slug, name]) => (
        <li key={slug} className="flex flex-wrap items-center gap-3 px-4 py-3">
          <AppMark slug={slug} size={28} />
          <label htmlFor={`grant-${slug}`} className="min-w-40 flex-1 text-sm font-medium text-ink">{name}</label>
          <select id={`grant-${slug}`} className="field w-auto min-w-44 py-1.5" disabled={disabled}
            value={value[slug] ?? ""} onChange={(e) => onChange({ ...value, [slug]: (e.target.value || null) as Level | null })}>
            <option value="">No access</option>
            {LEVELS.map((l) => <option key={l.value} value={l.value}>{l.label}</option>)}
          </select>
        </li>
      ))}
    </ul>
  );
}
