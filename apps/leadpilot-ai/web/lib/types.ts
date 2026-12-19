export type Role = "owner" | "admin" | "manager" | "rep";
export type Stage = "new" | "contacted" | "qualified" | "proposal" | "negotiation" | "won" | "lost";
export type Priority = "low" | "medium" | "high";
export type ActivityType = "call" | "meeting" | "email" | "whatsapp" | "task" | "note";

export const STAGES: Stage[] = ["new", "contacted", "qualified", "proposal", "negotiation", "won", "lost"];
export const PRIORITIES: Priority[] = ["low", "medium", "high"];
export const ACTIVITY_TYPES: ActivityType[] = ["call", "meeting", "email", "whatsapp", "task", "note"];

export interface User { id: string; full_name: string; email: string; created_at: string }
export interface Workspace { id: string; name: string; slug: string; role: Role }
export interface Member { id: string; user_id: string; full_name: string; email: string; role: Role; status: string }
export interface Contact { id: string; name: string; email: string | null; phone: string | null; company: string | null; created_at: string }
export interface Lead {
  id: string; title: string; contact_id: string | null; contact: Contact | null; source: string | null; industry: string | null;
  requirement: string | null; budget_range: string | null; status: Stage; priority: Priority; score: number;
  assigned_to: string | null; assignee_name: string | null; estimated_value: string | number | null;
  next_follow_up_at: string | null; last_contacted_at: string | null; lost_reason: string | null;
  created_at: string; updated_at: string; duplicate_of: string[];
}
export interface Opportunity {
  id: string; lead_id: string | null; lead_title: string | null; name: string; stage: Stage; amount: string | number;
  expected_close_date: string | null; owner_id: string | null; owner_name: string | null; win_loss_reason: string | null;
  stage_changed_at: string; created_at: string;
}
export interface Activity {
  id: string; lead_id: string | null; lead_title: string | null; activity_type: ActivityType; description: string;
  due_at: string | null; completed_at: string | null; assigned_to: string | null; assignee_name: string | null; created_at: string;
}
export interface Approval {
  id: string; agent_run_id: string; action_name: string; arguments: Record<string, unknown>; preview: string;
  status: "pending" | "executed" | "rejected" | "failed" | "expired"; result: Record<string, unknown> | null;
  expires_at: string; decided_at: string | null; created_at: string;
}
export interface ToolCall { tool: string; arguments: Record<string, unknown>; status: string; error?: string; approval_id?: string }
export interface ChatResponse { run_id: string; reply: string; tool_calls: ToolCall[]; proposed_actions: Approval[]; provider: string }
export interface AgentRun { id: string; agent_type: string; status: string; input_summary: string; result_summary: string | null; tool_calls: ToolCall[] | null; created_at: string }
export interface AuditEntry { id: string; actor_id: string | null; actor_type: string; action: string; entity_type: string; entity_id: string | null; before_data: unknown; after_data: unknown; created_at: string }
export interface Draft { id: string; lead_id: string | null; kind: "email" | "quote"; subject: string; body: string; line_items: { description: string; quantity: number; unit_price: number }[] | null; created_at: string }
export interface Summary {
  total_leads: number; new_leads_this_month: number; qualified_leads: number; open_opportunities: number; won_opportunities: number;
  lost_opportunities: number; follow_ups_due: number; overdue_activities: number; pipeline_value: number; won_value: number;
  conversion_rate: number; lead_conversion_rate: number;
}
