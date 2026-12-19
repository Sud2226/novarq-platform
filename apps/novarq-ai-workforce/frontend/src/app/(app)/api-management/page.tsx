"use client";
import { useState } from "react";
import { Copy, KeyRound, Plus } from "lucide-react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { Badge, Button, Card, CardBody, CardHeader, Empty, Field, Input, Modal, PageHeader, StatusBadge, Table, Td, Th, useToast } from "@/components/ui";
import { fmtDate } from "@/lib/utils";

const SCOPES = ["workflows.read", "workflows.execute", "executions.read", "documents.read", "documents.write", "emails.read", "emails.write", "reports.read", "tasks.read"];

export default function ApiManagement() {
  const { data: keys, reload } = useApi<any[]>("/api-keys");
  const { data: wfs } = useApi<any[]>("/workflows");
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [scopes, setScopes] = useState<string[]>(["workflows.read", "workflows.execute", "executions.read"]);
  const [created, setCreated] = useState<any>(null);
  const origin = typeof window !== "undefined" ? window.location.origin : "";
  async function create() {
    try { const r = await api("/api-keys", { body: { name, scopes } }); setCreated(r); setOpen(false); setName(""); reload(true); } catch (e: any) { toast(e.message, "err"); }
  }
  const hooks = (wfs || []).filter((w) => w.webhook_path || w.trigger_type === "api");
  return (
    <div>
      <PageHeader title="API Management" description="API keys for external systems, webhook endpoints and API-triggered workflows." icon={<KeyRound className="h-5 w-5" />} actions={<Button onClick={() => setOpen(true)}><Plus className="h-4 w-4" />Create API key</Button>} />
      {created && (
        <Card className="mb-6 border-emerald-200 bg-emerald-50/50 p-5">
          <p className="font-semibold text-emerald-800">API key created — copy it now, it will not be shown again.</p>
          <div className="mt-2 flex gap-2"><Input readOnly className="font-mono" value={created.key} /><Button variant="outline" onClick={() => { navigator.clipboard.writeText(created.key); toast("Copied"); }}><Copy className="h-4 w-4" /></Button></div>
        </Card>
      )}
      <Card>
        <CardHeader title="API keys" description="Keys are stored as SHA-256 hashes. Send as the X-API-Key header." />
        {(keys || []).length === 0 ? <Empty title="No API keys" /> : (
          <Table><thead><tr><Th>Name</Th><Th>Prefix</Th><Th>Scopes</Th><Th>Created</Th><Th>Last used</Th><Th>Status</Th><Th></Th></tr></thead><tbody>
            {keys!.map((k) => (
              <tr key={k.id}><Td className="font-medium">{k.name}</Td><Td className="font-mono text-xs">{k.prefix}…</Td><Td><div className="flex flex-wrap gap-1">{k.scopes.map((s: string) => <Badge key={s}>{s}</Badge>)}</div></Td>
                <Td className="text-xs">{fmtDate(k.created_at)}</Td><Td className="text-xs">{fmtDate(k.last_used_at)}</Td><Td><StatusBadge status={k.revoked ? "inactive" : "active"} /></Td>
                <Td>{!k.revoked && <Button size="sm" variant="ghost" className="text-rose-600" onClick={async () => { await api(`/api-keys/${k.id}`, { method: "DELETE" }); reload(true); }}>Revoke</Button>}</Td></tr>
            ))}
          </tbody></Table>
        )}
      </Card>
      <div className="mt-6 grid gap-6 xl:grid-cols-2">
        <Card>
          <CardHeader title="Webhook & API-triggered workflows" />
          {hooks.length === 0 ? <Empty title="None yet" description="Set a workflow's trigger to Webhook or API trigger in the designer." /> : (
            <div className="divide-y divide-slate-100">{hooks.map((w) => (
              <div key={w.id} className="px-5 py-3 text-sm"><p className="font-medium">{w.name} <Badge>{w.trigger_type}</Badge> <StatusBadge status={w.status} /></p>
                <p className="mt-1 break-all font-mono text-[11px] text-slate-500">POST {w.webhook_path ? origin + w.webhook_path : `${origin}/api/v1/workflows/${w.id}/run  (X-API-Key)`}</p></div>
            ))}</div>
          )}
        </Card>
        <Card>
          <CardHeader title="Quick start" />
          <CardBody>
            <pre className="overflow-auto rounded-lg bg-navy-950 p-4 text-[11px] leading-relaxed text-slate-200">{`# Run a workflow from your ERP
curl -X POST ${origin}/api/v1/workflows/<workflow_id>/run \\
  -H "X-API-Key: nvq_..." -H "Content-Type: application/json" \\
  -d '{"inputs": {"recipients": "cfo@company.in"}}'

# Poll the execution
curl ${origin}/api/v1/executions/<execution_id> -H "X-API-Key: nvq_..."

# Interactive OpenAPI docs
${origin.replace(":3000", ":8000")}/docs`}</pre>
          </CardBody>
        </Card>
      </div>
      <Modal open={open} onClose={() => setOpen(false)} title="Create API key" footer={<Button onClick={create} disabled={name.length < 2}>Create</Button>}>
        <div className="space-y-3">
          <Field label="Name"><Input value={name} onChange={(e) => setName(e.target.value)} placeholder="Tally connector" /></Field>
          <Field label="Scopes">
            <div className="flex flex-wrap gap-2">{SCOPES.map((s) => <label key={s} className="flex items-center gap-1.5 text-sm"><input type="checkbox" checked={scopes.includes(s)} onChange={() => setScopes(scopes.includes(s) ? scopes.filter((x) => x !== s) : [...scopes, s])} />{s}</label>)}</div>
          </Field>
        </div>
      </Modal>
    </div>
  );
}
