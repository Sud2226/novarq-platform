import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api } from "./api";

export interface Onboarding {
  steps: { key: string; done: boolean }[];
  completed: number;
  total: number;
  overdue_activities: number;
  pending_approvals: number;
}

const Ctx = createContext<{ data: Onboarding | null; refresh: () => void }>({ data: null, refresh: () => {} });

/** Getting-started progress and tab badge counts, refreshed whenever a tab gains focus. */
export function OnboardingProvider({ enabled, children }: { enabled: boolean; children: React.ReactNode }) {
  const [data, setData] = useState<Onboarding | null>(null);
  const refresh = useCallback(() => {
    if (enabled) api<Onboarding>("/dashboard/onboarding").then(setData).catch(() => {});
  }, [enabled]);
  useEffect(() => { refresh(); }, [refresh]);
  return <Ctx.Provider value={{ data, refresh }}>{children}</Ctx.Provider>;
}

export const useOnboarding = () => useContext(Ctx);
