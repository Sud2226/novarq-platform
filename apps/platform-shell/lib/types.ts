export type Level = "read_only" | "standard" | "manager" | "admin";
export type PlatformRole = "super_admin" | "platform_admin" | "app_admin" | "manager" | "standard" | "read_only";

export interface SessionUser { id: string; username: string; full_name: string; email: string | null; platform_role: PlatformRole }
export interface Session {
  user: SessionUser;
  must_change_password: boolean;
  csrf_token: string;
  access: { app: string; name: string; level: Level }[];
}
export interface MyApp {
  slug: string; name: string; path: string; level: Level; status: string; favorite: boolean;
  last_accessed_at: string | null; open_count: number;
}
export interface AdminUser {
  id: string; username: string; full_name: string; email: string | null; platform_role: PlatformRole;
  status: "active" | "disabled"; must_change_password: boolean; last_login_at: string | null; created_at: string;
  grants: Record<string, Level>;
}
export interface AdminApp {
  slug: string; name: string; description: string; path_prefix: string; logo_url: string; health_url: string;
  status: string; visible: boolean; maintenance: boolean; maintenance_message: string; sort_order: number;
  users_granted: number;
}
export interface AuditEntry { id: number; at: string; actor: string; action: string; target_type: string; target_id: string; ip: string; detail: Record<string, unknown> }
export interface Note { id: number; title: string; body: string; app: string | null; created_at: string; read: boolean }
