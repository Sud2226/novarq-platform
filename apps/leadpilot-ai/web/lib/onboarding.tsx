"use client";
import { usePathname } from "next/navigation";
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

/** Getting-started progress and sidebar badge counts; refreshed on every page change. */
export function OnboardingProvider({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const [data, setData] = useState<Onboarding | null>(null);
  const refresh = useCallback(() => {
    api<Onboarding>("/dashboard/onboarding").then(setData).catch(() => {});
  }, []);
  useEffect(() => {
    refresh();
  }, [path, refresh]);
  return <Ctx.Provider value={{ data, refresh }}>{children}</Ctx.Provider>;
}

export const useOnboarding = () => useContext(Ctx);
