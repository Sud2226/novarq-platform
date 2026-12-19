"use client";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { ApiError, api, setCsrf } from "./api";
import type { Session } from "./types";

// Keys the five apps used to keep their own tokens in this browser. Signing out clears them too.
const LEGACY_KEYS = ["lp_tokens", "lp_ws", "novarq.token", "novarq_token", "tm_token"];

interface Ctx {
  session: Session | null;
  loading: boolean;
  reload: () => Promise<Session | null>;
  login: (username: string, password: string) => Promise<Session>;
  logout: () => Promise<void>;
}

const SessionContext = createContext<Ctx | null>(null);

export function SessionProvider({ children }: { children: React.ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [loading, setLoading] = useState(true);

  const reload = useCallback(async () => {
    try {
      const s = await api<Session>("/auth/session");
      setCsrf(s.csrf_token);
      setSession(s);
      return s;
    } catch (e) {
      if (!(e instanceof ApiError) || e.status !== 401) console.error(e);
      setCsrf(null);
      setSession(null);
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    reload();
  }, [reload]);

  const login = async (username: string, password: string) => {
    const s = await api<Session>("/auth/login", { body: { username, password } });
    setCsrf(s.csrf_token);
    setSession(s);
    return s;
  };

  const logout = async () => {
    try {
      await api("/auth/logout", { method: "POST" });
    } catch {
      /* already signed out */
    }
    LEGACY_KEYS.forEach((k) => {
      try {
        localStorage.removeItem(k);
      } catch {
        /* storage unavailable */
      }
    });
    setCsrf(null);
    setSession(null);
  };

  return <SessionContext.Provider value={{ session, loading, reload, login, logout }}>{children}</SessionContext.Provider>;
}

export function useSession() {
  const ctx = useContext(SessionContext);
  if (!ctx) throw new Error("useSession outside SessionProvider");
  return ctx;
}
