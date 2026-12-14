"use client";
import Link from "next/link";
import { useState } from "react";
import { ListTodo, Plus } from "lucide-react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Card, Empty, Field, Input, Loading, Modal, PageHeader, Select, Switch, Textarea, useToast } from "@/components/ui";
import { fmtDate } from "@/lib/utils";

const COLS = [{ key: "open", label: "Open" }, { key: "in_progress", label: "In progress" }, { key: "done", label: "Done" }];
const PRI: Record<string, string> = { high: "red", medium: "amber", low: "gray" };

export default function Tasks() {
  const [mine, setMine] = useState(false);
  const { data, loading, reload } = useApi<any[]>(`/tasks${mine ? "?mine=true" : ""}`, { poll: 10000 });
  const { data: users } = useApi<any[]>("/users");
  const { can } = useAuth();
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ title: "", description: "", priority: "medium", assignee_id: "" });
  async function move(id: string, status: string) { try { await api(`/tasks/${id}`, { method: "PATCH", body: { status } }); reload(true); } catch (e: any) { toast(e.message, "err"); } }
  async function create() {
    try { await api("/tasks", { body: { ...f, assignee_id: f.assignee_id || null } }); setOpen(false); setF({ title: "", description: "", priority: "medium", assignee_id: "" }); reload(true); toast("Task created"); } catch (e: any) { toast(e.message, "err"); }
  }
  return (
    <div>
      <PageHeader title="Task Management" description="Follow-ups created by digital employees and your team." icon={<ListTodo className="h-5 w-5" />}
        actions={<><Switch checked={mine} onChange={setMine} label="Assigned to me" />{can("tasks.write") && <Button onClick={() => setOpen(true)}><Plus className="h-4 w-4" />New task</Button>}</>} />
      {loading ? <Loading /> : (
        <div className="grid gap-4 lg:grid-cols-3">
          {COLS.map((c) => {
            const items = (data || []).filter((t) => t.status === c.key);
            return (
              <div key={c.key} className="rounded-xl bg-slate-100/70 p-3">
                <p className="mb-3 px-1 text-sm font-semibold text-slate-700">{c.label} <span className="text-slate-400">{items.length}</span></p>
                <div className="space-y-3">
                  {items.length === 0 && <Empty title="No tasks" />}
                  {items.map((t) => (
                    <Card key={t.id} className="p-4">
                      <div className="flex items-start justify-between gap-2"><p className="text-sm font-medium text-navy-900">{t.title}</p><Badge tone={PRI[t.priority]}>{t.priority}</Badge></div>
                      {t.description && <p className="mt-1 whitespace-pre-line text-xs text-slate-500 line-clamp-4">{t.description}</p>}
                      <p className="mt-2 text-[11px] text-slate-500">{t.assignee || "Unassigned"} · due {fmtDate(t.due_at)}</p>
                      {t.execution_id && <Link className="text-[11px] text-electric-600" href={`/executions/${t.execution_id}`}>Created by a workflow run</Link>}
                      {can("tasks.write") && (
                        <div className="mt-3 flex gap-1.5">
                          {COLS.filter((x) => x.key !== c.key).map((x) => <Button key={x.key} size="sm" variant="outline" onClick={() => move(t.id, x.key)}>{x.label}</Button>)}
                        </div>
                      )}
                    </Card>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      )}
      <Modal open={open} onClose={() => setOpen(false)} title="New task" footer={<Button onClick={create} disabled={f.title.length < 2}>Create</Button>}>
        <div className="space-y-3">
          <Field label="Title"><Input value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></Field>
          <Field label="Description"><Textarea value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Priority"><Select value={f.priority} onChange={(v) => setF({ ...f, priority: v })} options={["low", "medium", "high"]} /></Field>
            <Field label="Assignee"><Select value={f.assignee_id} onChange={(v) => setF({ ...f, assignee_id: v })} placeholder="Unassigned" options={(users || []).map((u) => ({ value: u.id, label: u.full_name }))} /></Field>
          </div>
        </div>
      </Modal>
    </div>
  );
}
