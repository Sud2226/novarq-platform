"use client";
import Link from "next/link";
import { useRef, useState } from "react";
import { AlertTriangle, Mail, Paperclip, RefreshCw, Upload } from "lucide-react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Card, CardHeader, Empty, Loading, Notice, PageHeader, Select, StatusBadge, Tabs, Textarea, useToast } from "@/components/ui";
import { cn, fmtDate, titleCase } from "@/lib/utils";

const INTENT_TONE: Record<string, string> = { invoice: "violet", purchase_order: "blue", sales_enquiry: "green", support: "amber", payment: "blue", hr: "gray", general: "gray" };

export default function Emails() {
  const [intent, setIntent] = useState("");
  const [tab, setTab] = useState("inbox");
  const { data, loading, reload } = useApi<any[]>(`/emails${intent ? `?intent=${intent}` : ""}`, { poll: 10000 });
  const { data: integ } = useApi<any[]>("/integrations");
  const { data: outbound, reload: reloadOut } = useApi<any[]>("/outbound");
  const { data: depts } = useApi<any[]>("/departments");
  const [sel, setSel] = useState<string | null>(null);
  const { data: email, reload: reloadEmail } = useApi<any>(sel ? `/emails/${sel}` : null);
  const { can } = useAuth();
  const toast = useToast();
  const file = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const mailboxes = (integ || []).filter((i) => ["imap", "gmail", "outlook"].includes(i.type));

  async function importEml(files: FileList | null) {
    if (!files?.length) return;
    setBusy("import");
    try {
      for (const f of Array.from(files)) {
        const fd = new FormData(); fd.append("file", f);
        const r = await api("/emails/import", { form: fd });
        toast(r.created ? `Imported “${r.email.subject}” (${r.email.intent})${r.executions_started.length ? ` · ${r.executions_started.length} workflow run(s) started` : ""}` : "Email already imported");
        setSel(r.email.id);
      }
      reload(true);
    } catch (e: any) { toast(e.message, "err"); } finally { setBusy(null); if (file.current) file.current.value = ""; }
  }
  async function sync(id: string) {
    setBusy(id);
    try { const r = await api(`/emails/sync/${id}`, { method: "POST" }); toast(`${r.new_emails} new email(s)`); reload(true); } catch (e: any) { toast(e.message, "err"); } finally { setBusy(null); }
  }

  return (
    <div>
      <PageHeader title="Email Automation" description="Emails are classified by intent, routed to departments and can trigger workflows. Content is treated as untrusted data." icon={<Mail className="h-5 w-5" />}
        actions={can("emails.write") && <>
          {mailboxes.map((m) => <Button key={m.id} variant="outline" loading={busy === m.id} onClick={() => sync(m.id)}><RefreshCw className="h-4 w-4" />Sync {m.name}</Button>)}
          <input ref={file} type="file" accept=".eml" multiple hidden onChange={(e) => importEml(e.target.files)} />
          <Button loading={busy === "import"} onClick={() => file.current?.click()}><Upload className="h-4 w-4" />Import .eml</Button>
        </>} />
      {mailboxes.length === 0 && <div className="mb-4"><Notice>No mailbox connected. Import .eml files (e.g. from <code>samples/</code>) or connect an IMAP mailbox (Gmail App Password or Outlook OAuth token) under <Link className="underline" href="/integrations">Integrations</Link> for automatic polling every 5 minutes.</Notice></div>}
      <div className="mb-4 flex items-center gap-3">
        <Tabs value={tab} onChange={setTab} tabs={[{ value: "inbox", label: `Inbox (${data?.length ?? 0})` }, { value: "outbox", label: `Drafts & outbox (${outbound?.length ?? 0})` }]} />
        {tab === "inbox" && <Select className="w-48" value={intent} onChange={setIntent} placeholder="All intents" options={["invoice", "purchase_order", "sales_enquiry", "support", "payment", "hr", "general"].map((v) => ({ value: v, label: titleCase(v) }))} />}
      </div>
      {tab === "inbox" ? (
        <div className="grid gap-4 xl:grid-cols-5">
          <Card className="xl:col-span-2">
            {loading ? <Loading /> : (data || []).length === 0 ? <Empty title="No emails" /> : (
              <div className="max-h-[70vh] divide-y divide-slate-100 overflow-y-auto scrollbar-thin">
                {data!.map((e) => (
                  <button key={e.id} onClick={() => setSel(e.id)} className={cn("block w-full px-4 py-3 text-left hover:bg-slate-50", sel === e.id && "bg-electric-50/60")}>
                    <div className="flex items-center justify-between gap-2">
                      <p className="truncate text-sm font-medium text-slate-900">{e.from_name || e.from_addr}</p>
                      <span className="shrink-0 text-[11px] text-slate-400">{fmtDate(e.received_at)}</span>
                    </div>
                    <p className="truncate text-sm text-slate-700">{e.subject}</p>
                    <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                      <Badge tone={INTENT_TONE[e.intent] || "gray"}>{titleCase(e.intent)}</Badge>
                      {e.is_urgent && <Badge tone="red"><AlertTriangle className="h-3 w-3" />Urgent</Badge>}
                      {e.attachments.length > 0 && <Badge><Paperclip className="h-3 w-3" />{e.attachments.length}</Badge>}
                      <StatusBadge status={e.status} />
                    </div>
                  </button>
                ))}
              </div>
            )}
          </Card>
          <Card className="xl:col-span-3">
            {!email ? <Empty title="Select an email" description="See classification, attachments, draft replies and the workflows it triggered." /> : (
              <div>
                <CardHeader title={email.subject} description={`${email.from_name ? email.from_name + " · " : ""}${email.from_addr} · ${fmtDate(email.received_at)}`}
                  action={can("emails.write") && <div className="flex gap-2">
                    <Button size="sm" variant="outline" onClick={async () => { await api(`/emails/${email.id}/draft`, { method: "POST" }); toast("Draft reply created"); reloadEmail(); reloadOut(true); }}>Draft reply</Button>
                    {email.status === "new" && <Button size="sm" variant="ghost" onClick={async () => { await api(`/emails/${email.id}`, { method: "PATCH", body: { status: "processed" } }); reload(true); reloadEmail(); }}>Mark processed</Button>}
                  </div>} />
                <div className="space-y-4 p-5">
                  <div className="flex flex-wrap gap-2 text-xs">
                    <Badge tone={INTENT_TONE[email.intent] || "gray"}>Intent: {titleCase(email.intent)} ({Math.round((email.intent_confidence || 0) * 100)}%)</Badge>
                    <Badge>Category: {email.category}</Badge>
                    {email.is_urgent && <Badge tone="red">Urgent</Badge>}
                    <Badge tone="blue">Routed to: {(depts || []).find((d) => d.id === email.routed_department_id)?.name || "—"}</Badge>
                  </div>
                  <pre className="max-h-72 overflow-auto whitespace-pre-wrap rounded-lg bg-slate-50 p-4 font-sans text-sm text-slate-700 scrollbar-thin">{email.body_text}</pre>
                  {email.attachments.length > 0 && (
                    <div><p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Attachments</p>
                      {email.attachments.map((a: any, i: number) => (
                        <div key={i} className="mb-1.5 flex items-center justify-between rounded-lg border border-slate-100 px-3 py-2 text-sm">
                          <span className="flex items-center gap-2"><Paperclip className="h-4 w-4 text-slate-400" />{a.filename} <span className="text-xs text-slate-400">{Math.round(a.size / 1024)} KB</span></span>
                          {a.document_id ? <Link className="text-electric-600" href={`/documents/${a.document_id}`}>Open in OCR workspace</Link> : <span className="text-xs text-slate-400">{a.skipped}</span>}
                        </div>
                      ))}
                    </div>
                  )}
                  {email.executions.length > 0 && (
                    <div><p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Triggered workflows</p>
                      {email.executions.map((x: any) => <Link key={x.id} href={`/executions/${x.id}`} className="mb-1.5 flex items-center justify-between rounded-lg border border-slate-100 px-3 py-2 text-sm hover:bg-slate-50">{x.workflow}<StatusBadge status={x.status} /></Link>)}
                    </div>
                  )}
                  {email.outbound.length > 0 && (
                    <div><p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Draft replies</p>
                      {email.outbound.map((o: any) => <div key={o.id} className="mb-2 rounded-lg border border-slate-100 p-3 text-sm"><div className="mb-1 flex justify-between"><span className="font-medium">{o.subject}</span><StatusBadge status={o.status} /></div><p className="whitespace-pre-line text-slate-600">{o.body}</p></div>)}
                    </div>
                  )}
                </div>
              </div>
            )}
          </Card>
        </div>
      ) : <Outbox items={outbound || []} reload={() => reloadOut(true)} />}
    </div>
  );
}

function Outbox({ items, reload }: { items: any[]; reload: () => void }) {
  const { can } = useAuth();
  const toast = useToast();
  const [edit, setEdit] = useState<Record<string, string>>({});
  if (items.length === 0) return <Card><Empty title="No drafts" description="Draft replies created by you or by workflows appear here. Nothing is sent without approval." /></Card>;
  return (
    <div className="space-y-3">
      <Notice tone="amber">Sending follows the <b>email.send</b> approval policy and needs a connected SMTP integration. Drafts are never sent automatically.</Notice>
      {items.map((o) => (
        <Card key={o.id} className="p-4">
          <div className="flex items-start justify-between gap-3">
            <div><p className="font-medium text-navy-900">{o.subject}</p><p className="text-xs text-slate-500">To {o.to.join(", ")} · {fmtDate(o.created_at)}{o.attachments.length ? ` · 📎 ${o.attachments.join(", ")}` : ""}</p></div>
            <StatusBadge status={o.status} />
          </div>
          {o.status === "draft" && can("emails.write") ? (
            <Textarea className="mt-3" rows={5} value={edit[o.id] ?? o.body} onChange={(e) => setEdit({ ...edit, [o.id]: e.target.value })} />
          ) : <p className="mt-3 whitespace-pre-line text-sm text-slate-600">{o.body}</p>}
          {o.error && <p className="mt-2 text-xs text-rose-600">{o.error}</p>}
          {["draft", "failed", "approved"].includes(o.status) && (
            <div className="mt-3 flex gap-2">
              {edit[o.id] !== undefined && <Button size="sm" variant="outline" onClick={async () => { await api(`/outbound/${o.id}`, { method: "PATCH", body: { body: edit[o.id] } }); toast("Draft saved"); reload(); }}>Save draft</Button>}
              {can("emails.send") && o.status !== "approved" && <Button size="sm" onClick={async () => { try { const r = await api(`/outbound/${o.id}/send`, { method: "POST" }); toast(r.status === "pending_approval" ? "Sent for approval" : r.error || "Sent"); reload(); } catch (e: any) { toast(e.message, "err"); } }}>Request send</Button>}
            </div>
          )}
        </Card>
      ))}
    </div>
  );
}
