"use client";
import { useAuth } from "./auth";
import { useApi } from "./hooks";
import type { Member } from "./types";

export function useMembers() {
  const { workspace } = useAuth();
  return useApi<Member[]>(workspace ? `/workspaces/${workspace.id}/members` : null).data ?? [];
}
