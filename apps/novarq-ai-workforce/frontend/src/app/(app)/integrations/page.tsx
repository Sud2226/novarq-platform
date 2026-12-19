"use client";
import { useState } from "react";
import { Globe, KeyRound, Plug, Plus, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Card, CardBody, CardHeader, Empty, Field, Input, Modal, Notice, PageHeader, Select, StatusBadge, Table, Td, Th, Textarea, useToast } from "@/components/ui";
import { fmtDate, timeAgo, titleCase } from "@/lib/utils";

export default function Integrations() {
  const { data: types } = useApi<any[]>("/integrations/types");
  const { data: integ, reload } = useApi<any[]>("/integrations");
  const { can } = useAuth();
  const manage = can("integrations.manage");
  const { data: creds, reload: reloadCreds } = useApi<any[]>(manage ? "/credentials" : null);
  const { data: apps, reload: reloadApps } = useApi<any[]>("/applications");
  const { data: llm } = useApi<any>("/system/llm");
  const toast = useToast();
  const [modal, setModal] = useState<string | null>(null);
  const [f, setF] = useState<any>({});
  const [busy, setBusy] = useState<string | null>(null);

  async function save() {
    setBusy("save");
    try {
      if (modal === "credential") { await api("/credentials", { body: f }); reloadCreds(true); }
      else if (modal === "application") { await api("/applications", { body: { ...f, allowed_domains: (f.allowed_domains || "").split(",").map((x: string) => x.trim()).filter(Boolean), credential_id: f.credential_id || null } }); reloadApps(true); }
      else {
        const config: any = { host: f.host, port: Number(f.port || (f.type === "smtp" ? 587 : 993)) };
        if (f.type === "imap") config.folder = f.folder || "INBOX";
        if (f.type === "smtp") config.from_address = f.from_address;
        await api("/integrations", { body: { type: f.type, name: f.name, config, credential_id: f.credential_id || null } }); reload(true);
      }
      setModal(null); setF({}); toast("Saved");
    } catch (e: any) { toast(e.message, "err"); } finally { setBusy(null); }
  }
  async function test(id: string) {
    setBusy(id);
    try { const r = await api(`/integrations/${id}/test`, { method: "POST" }); toast(r.status === "connected" ? r.status_message : `Failed: ${r.status_message}`, r.status === "connected" ? "ok" : "err"); reload(true); } finally { setBusy(null); }
  }

  return (
    <div>
      <PageHeader title="Application Integrations" description="Mailboxes, SMTP, REST APIs, web applications and the encrypted credential vault." icon={<Plug className="h-5 w-5" />}
        actions={manage && <><Button variant="outline" onClick={() => { setF({ kind: "password" }); setModal("credential"); }}><KeyRound className="h-4 w-4" />Add credential</Button><Button variant="outline" onClick={() => { setF({ kind: "web" }); setModal("application"); }}><Globe className="h-4 w-4" />Add application</Button><Button onClick={() => { setF({ type: "imap" }); setModal("integration"); }}><Plus className="h-4 w-4" />Connect integration</Button></>} />
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {(types || []).map((t) => {
          const mine = (integ || []).filter((i) => i.type === t.type);
          return (
            <Card key={t.type} className="flex flex-col p-5">
              <div className="flex items-start justify-between gap-2"><p className="font-semibold text-navy-900">{t.name}</p>{t.status === "available" ? <Badge tone="green">Available</Badge> : <Badge tone="amber">Needs OAuth app</Badge>}</div>
              <p className="mt-2 flex-1 text-xs text-slate-500">{t.help}</p>
              {mine.map((i) => (
                <div key={i.id} className="mt-3 rounded-lg border border-slate-100 p-2.5 text-sm">
                  <div className="flex items-center justify-between"><span className="font-medium">{i.name}</span><StatusBadge status={i.status} /></div>
                  {i.status_message && <p className="mt-1 text-[11px] text-slate-500">{i.status_message}</p>}
                  <p className="text-[11px] text-slate-400">{i.config?.host}{i.last_synced_at ? ` · synced ${timeAgo(i.last_synced_at)}` : ""}</p>
                  {manage && <div className="mt-2 flex gap-2"><Button size="sm" variant="outline" loading={busy === i.id} onClick={() => test(i.id)}>Test connection</Button><Button size="sm" variant="ghost" onClick={async () => { await api(`/integrations/${i.id}`, { method: "DELETE" }); reload(true); }}><Trash2 className="h-3.5 w-3.5" /></Button></div>}
                </div>
              ))}
            </Card>
          );
        })}
        <Card className="flex flex-col p-5">
          <div className="flex items-start justify-between gap-2"><p className="font-semibold text-navy-900">LLM provider</p>{llm?.configured ? <Badge tone="green">Configured</Badge> : <Badge tone="amber">Not configured</Badge>}</div>
          <p className="mt-2 text-xs text-slate-500">{llm?.configured ? `${llm.provider} · ${llm.model}` : "Optional. Set LLM_PROVIDER (openai_compatible | anthropic), LLM_MODEL, LLM_API_KEY and LLM_BASE_URL in the backend environment. Works with OpenAI, Anthropic, Ollama, vLLM or LM Studio. Without it, Copilot and extraction use deterministic rules."}</p>
        </Card>
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-2">
        <Card>
          <CardHeader title="Applications" description="Allow-listed web apps and APIs. Browser and REST nodes can only reach these domains." />
          {(apps || []).length === 0 ? <Empty title="No applications" /> : (
            <Table><thead><tr><Th>Name</Th><Th>Kind</Th><Th>Domains</Th><Th></Th></tr></thead><tbody>
              {apps!.map((a) => <tr key={a.id}><Td><p className="font-medium">{a.name}</p><p className="text-xs text-slate-500">{a.base_url}</p></Td><Td>{titleCase(a.kind)}</Td><Td className="text-xs">{(a.allowed_domains || []).join(", ") || "base URL host"}</Td>
                <Td>{manage && <Button size="sm" variant="ghost" onClick={async () => { await api(`/applications/${a.id}`, { method: "DELETE" }); reloadApps(true); }}><Trash2 className="h-3.5 w-3.5" /></Button>}</Td></tr>)}
            </tbody></Table>
          )}
        </Card>
        {manage && (
          <Card>
            <CardHeader title="Credential vault" description="Secrets are Fernet-encrypted at rest and never returned by the API." />
            {(creds || []).length === 0 ? <Empty title="No credentials" /> : (
              <Table><thead><tr><Th>Name</Th><Th>Kind</Th><Th>Username</Th><Th>Last used</Th><Th></Th></tr></thead><tbody>
                {creds!.map((c) => <tr key={c.id}><Td className="font-medium">{c.name}</Td><Td>{titleCase(c.kind)}</Td><Td>{c.username || "—"}</Td><Td className="text-xs">{fmtDate(c.last_used_at)}</Td>
                  <Td><Button size="sm" variant="ghost" onClick={async () => { if (confirm("Delete credential?")) { await api(`/credentials/${c.id}`, { method: "DELETE" }); reloadCreds(true); } }}><Trash2 className="h-3.5 w-3.5" /></Button></Td></tr>)}
              </tbody></Table>
            )}
          </Card>
        )}
      </div>

      <Modal open={!!modal} onClose={() => setModal(null)} title={modal === "credential" ? "Add credential" : modal === "application" ? "Add application" : "Connect integration"} footer={<Button onClick={save} loading={busy === "save"}>Save</Button>}>
        <div className="space-y-3">
          {modal === "credential" && (<>
            <Field label="Name"><Input value={f.name || ""} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="Gmail app password" /></Field>
            <Field label="Kind"><Select value={f.kind} onChange={(v) => setF({ ...f, kind: v })} options={["password", "api_key", "oauth_token", "basic"]} /></Field>
            <Field label="Username / email"><Input value={f.username || ""} onChange={(e) => setF({ ...f, username: e.target.value })} /></Field>
            <Field label="Secret"><Input type="password" value={f.secret || ""} onChange={(e) => setF({ ...f, secret: e.target.value })} /></Field>
          </>)}
          {modal === "application" && (<>
            <Field label="Name"><Input value={f.name || ""} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="Vendor portal" /></Field>
            <Field label="Kind"><Select value={f.kind} onChange={(v) => setF({ ...f, kind: v })} options={["web", "api", "file", "desktop"]} /></Field>
            <Field label="Base URL"><Input value={f.base_url || ""} onChange={(e) => setF({ ...f, base_url: e.target.value })} placeholder="https://portal.vendor.com" /></Field>
            <Field label="Additional allowed domains" hint="comma separated"><Input value={f.allowed_domains || ""} onChange={(e) => setF({ ...f, allowed_domains: e.target.value })} /></Field>
            <Field label="Login credential"><Select value={f.credential_id || ""} onChange={(v) => setF({ ...f, credential_id: v })} placeholder="None" options={(creds || []).map((c) => ({ value: c.id, label: c.name }))} /></Field>
            <Field label="Description"><Textarea value={f.description || ""} onChange={(e) => setF({ ...f, description: e.target.value })} /></Field>
          </>)}
          {modal === "integration" && (<>
            <Field label="Type"><Select value={f.type} onChange={(v) => setF({ ...f, type: v })} options={(types || []).map((t) => ({ value: t.type, label: t.name }))} /></Field>
            <Notice>{(types || []).find((t) => t.type === f.type)?.help}</Notice>
            <Field label="Name"><Input value={f.name || ""} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="Accounts inbox" /></Field>
            {["imap", "smtp", "gmail", "outlook"].includes(f.type) && <div className="grid grid-cols-3 gap-2"><Field label="Host" className="col-span-2"><Input value={f.host || ""} onChange={(e) => setF({ ...f, host: e.target.value })} placeholder={f.type === "smtp" ? "smtp.gmail.com" : "imap.gmail.com"} /></Field><Field label="Port"><Input value={f.port || ""} onChange={(e) => setF({ ...f, port: e.target.value })} placeholder={f.type === "smtp" ? "587" : "993"} /></Field></div>}
            {f.type === "smtp" && <Field label="From address"><Input value={f.from_address || ""} onChange={(e) => setF({ ...f, from_address: e.target.value })} /></Field>}
            <Field label="Credential"><Select value={f.credential_id || ""} onChange={(v) => setF({ ...f, credential_id: v })} placeholder="Select credential (add one first)" options={(creds || []).map((c) => ({ value: c.id, label: `${c.name} (${c.kind})` }))} /></Field>
          </>)}
        </div>
      </Modal>
    </div>
  );
}
