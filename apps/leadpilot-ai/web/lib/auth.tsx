"use client";
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, setOnAuthLost, tokenStore } from "./api";
import type { Role, User, Workspace } from "./types";

interface AuthState {
  user: User | null;
  workspaces: Workspace[];
  workspace: Workspace | null;
  role: Role | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (body: { full_name: string; email: string; password: string; workspace_name?: string; invite_token?: string }) => Promise<void>;
  logout: () => Promise<void>;
  switchWorkspace: (id: string) => void;
  reload: () => Promise<void>;
  can: (min: Role) => boolean;
}

const RANK: Record<Role, number> = { rep: 1, manager: 2, admin: 3, owner: 4 };
const Ctx = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [wsId, setWsId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const reload = useCallback(async () => {
    if (!tokenStore.get()) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const me = await api<{ user: User; workspaces: Workspace[] }>("/auth/me");
      setUser(me.user);
      setWorkspaces(me.workspaces);
      const saved = tokenStore.workspace();
      const ws = me.workspaces.find((w) => w.id === saved) || me.workspaces[0] || null;
      tokenStore.setWorkspace(ws?.id ?? null);
      setWsId(ws?.id ?? null);
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    setOnAuthLost(() => setUser(null));
    reload();
  }, [reload]);

  const login = async (email: string, password: string) => {
    tokenStore.set(await api("/auth/login", { body: { email, password }, auth: false }));
    await reload();
  };
  const register: AuthState["register"] = async (body) => {
    tokenStore.set(await api("/auth/register", { body, auth: false }));
    tokenStore.setWorkspace(null);
    await reload();
  };
  const logout = async () => {
    const t = tokenStore.get();
    if (t) await api("/auth/logout", { body: { refresh_token: t.refresh_token }, auth: false }).catch(() => {});
    tokenStore.set(null);
    tokenStore.setWorkspace(null);
    setUser(null);
  };
  const switchWorkspace = (id: string) => {
    tokenStore.setWorkspace(id);
    setWsId(id);
    window.location.href = "/dashboard";
  };

  const workspace = workspaces.find((w) => w.id === wsId) || null;
  const role = workspace?.role ?? null;
  const value = useMemo<AuthState>(
    () => ({ user, workspaces, workspace, role, loading, login, register, logout, switchWorkspace, reload, can: (min) => !!role && RANK[role] >= RANK[min] }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [user, workspaces, workspace, role, loading],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth() {
  const v = useContext(Ctx);
  if (!v) throw new Error("useAuth outside AuthProvider");
  return v;
}
