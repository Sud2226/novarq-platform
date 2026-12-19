import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, session } from "./api";
import type { Role, User, Workspace } from "./types";

interface Auth {
  user: User | null; workspace: Workspace | null; workspaces: Workspace[]; loading: boolean; role: Role | null;
  login: (email: string, password: string) => Promise<void>;
  register: (full_name: string, email: string, password: string, workspace_name: string) => Promise<void>;
  logout: () => Promise<void>;
  switchWorkspace: (id: string) => Promise<void>;
}
const Ctx = createContext<Auth | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [wsId, setWsId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const reload = useCallback(async () => {
    try {
      if (!session.tokens) { setUser(null); return; }
      const me = await api<{ user: User; workspaces: Workspace[] }>("/auth/me");
      const ws = me.workspaces.find((w) => w.id === session.workspace) || me.workspaces[0] || null;
      await session.setWorkspace(ws?.id ?? null);
      setWorkspaces(me.workspaces);
      setWsId(ws?.id ?? null);
      setUser(me.user);
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    session.onAuthLost(() => setUser(null));
    session.load().then(reload);
  }, [reload]);

  const value: Auth = {
    user, workspaces, loading,
    workspace: workspaces.find((w) => w.id === wsId) || null,
    role: workspaces.find((w) => w.id === wsId)?.role ?? null,
    login: async (email, password) => {
      await session.setTokens(await api("/auth/login", { body: { email, password }, auth: false }));
      await reload();
    },
    register: async (full_name, email, password, workspace_name) => {
      await session.setTokens(await api("/auth/register", { body: { full_name, email, password, workspace_name: workspace_name || undefined }, auth: false }));
      await session.setWorkspace(null);
      await reload();
    },
    logout: async () => {
      const t = session.tokens;
      if (t) await api("/auth/logout", { body: { refresh_token: t.refresh_token }, auth: false }).catch(() => {});
      await session.setTokens(null);
      await session.setWorkspace(null);
      setUser(null);
    },
    switchWorkspace: async (id) => {
      await session.setWorkspace(id);
      setWsId(id);
    },
  };
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export const useAuth = () => {
  const v = useContext(Ctx);
  if (!v) throw new Error("useAuth outside provider");
  return v;
};
