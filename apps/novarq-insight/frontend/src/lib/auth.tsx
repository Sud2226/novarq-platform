import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { ApiError, ON_PLATFORM, api, goToPlatformLogin, tokenStore } from "./api";
import type { User } from "./types";

type AuthCtx = {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (body: { organization_name: string; full_name: string; email: string; password: string }) => Promise<void>;
  logout: () => void;
  refresh: () => Promise<void>;
  can: (perm: string) => boolean;
};

const Ctx = createContext<AuthCtx | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const qc = useQueryClient();

  const refresh = useCallback(async () => {
    if (ON_PLATFORM && !tokenStore.get()) {
      // Behind the platform: swap the gateway's pass for an Insight session. No pass means the platform
      // session ended, so go back to the platform's sign-in.
      try {
        const r = await api<{ access_token: string; user: User }>("/api/auth/platform", { method: "POST" });
        tokenStore.set(r.access_token);
        setUser(r.user);
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) {
          goToPlatformLogin();
          return;
        }
        setUser(null);
      } finally {
        setLoading(false);
      }
      return;
    }
    if (!tokenStore.get()) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      setUser(await api<User>("/api/auth/me"));
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
    const onLogout = () => {
      qc.clear();
      if (ON_PLATFORM) {
        // The Insight token expired or was revoked: get a new one if the platform session is still good.
        setLoading(true);
        refresh();
        return;
      }
      setUser(null);
    };
    window.addEventListener("novarq:logout", onLogout);
    return () => window.removeEventListener("novarq:logout", onLogout);
  }, [refresh, qc]);

  const handle = (r: { access_token: string; user: User }) => {
    tokenStore.set(r.access_token);
    qc.clear();
    setUser(r.user);
  };

  const value: AuthCtx = {
    user,
    loading,
    refresh,
    login: async (email, password) => handle(await api("/api/auth/login", { body: { email, password } })),
    register: async (body) => handle(await api("/api/auth/register", { body })),
    logout: () => {
      tokenStore.clear();
      if (ON_PLATFORM) {
        window.location.assign("/logout"); // signs out of the whole platform
        return;
      }
      qc.clear();
      setUser(null);
    },
    can: (perm) => !!user?.permissions.includes(perm),
  };
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth() {
  const c = useContext(Ctx);
  if (!c) throw new Error("useAuth outside provider");
  return c;
}
