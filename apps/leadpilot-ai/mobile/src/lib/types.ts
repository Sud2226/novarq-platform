export type Role = "owner" | "admin" | "manager" | "rep";
export type Stage = "new" | "contacted" | "qualified" | "proposal" | "negotiation" | "won" | "lost";
export const STAGES: Stage[] = ["new", "contacted", "qualified", "proposal", "negotiation", "won", "lost"];
export const ACTIVITY_TYPES = ["call", "meeting", "email", "whatsapp", "task", "note"] as const;
export type ActivityType = (typeof ACTIVITY_TYPES)[number];

export interface User { id: string; full_name: string; email: string }
export interface Workspace { id: string; name: string; role: Role }
export interface Contact { id: string; name: string; email: string | null; phone: string | null; company: string | null }
export interface Lead {
  id: string; title: string; contact: Contact | null; source: string | null; industry: string | null; requirement: string | null;
  status: Stage; priority: "low" | "medium" | "high"; score: number; assignee_name: string | null; estimated_value: string | number | null;
  next_follow_up_at: string | null; last_contacted_at: string | null; budget_range: string | null; duplicate_of: string[];
}
export interface Opportunity { id: string; lead_id: string | null; name: string; stage: Stage; amount: string | number; owner_name: string | null; expected_close_date: string | null }
export interface Activity { id: string; lead_id: string | null; lead_title: string | null; activity_type: ActivityType; description: string; due_at: string | null; completed_at: string | null; created_at: string; assignee_name: string | null }
export interface Approval { id: string; action_name: string; preview: string; status: string; expires_at: string }
export interface ChatResponse { run_id: string; reply: string; tool_calls: { tool: string; status: string }[]; proposed_actions: Approval[]; provider: string }
export interface Summary { total_leads: number; new_leads_this_month: number; open_opportunities: number; pipeline_value: number; follow_ups_due: number; overdue_activities: number; conversion_rate: number; qualified_leads: number; won_opportunities: number }
