"use client";
import { useState } from "react";
import { ScrollText } from "lucide-react";
import { useApi } from "@/lib/hooks";
import { Badge, Button, Card, Empty, Input, Loading, PageHeader, Select, Table, Td, Th } from "@/components/ui";
import { fmtDate, titleCase } from "@/lib/utils";

const ACTOR_TONE: Record<string, string> = { user: "gray", bot: "blue", system: "navy", api: "violet", copilot: "violet" };

export default function Audit() {
  const [action, setAction] = useState("");
  const [actor, setActor] = useState("");
  const [page, setPage] = useState(0);
  const { data, loading } = useApi<any>(`/audit-logs?limit=50&offset=${page * 50}${action ? `&action=${encodeURIComponent(action)}` : ""}${actor ? `&actor_type=${actor}` : ""}`);
  return (
    <div>
      <PageHeader title="Audit Logs" description="Immutable trail of user, bot, API and Copilot actions in this organisation." icon={<ScrollText className="h-5 w-5" />}
        actions={<><Input className="w-56" placeholder="Filter action (e.g. approval)" value={action} onChange={(e) => { setAction(e.target.value); setPage(0); }} /><Select className="w-36" value={actor} onChange={(v) => { setActor(v); setPage(0); }} placeholder="All actors" options={["user", "bot", "system", "api", "copilot"]} /></>} />
      <Card>
        {loading ? <Loading /> : (data?.items || []).length === 0 ? <Empty title="No audit entries" /> : (
          <Table><thead><tr><Th>When</Th><Th>Actor</Th><Th>Action</Th><Th>Entity</Th><Th>Details</Th><Th>IP</Th></tr></thead><tbody>
            {data.items.map((a: any) => (
              <tr key={a.id}><Td className="whitespace-nowrap text-xs">{fmtDate(a.created_at)}</Td><Td><Badge tone={ACTOR_TONE[a.actor_type]}>{a.actor_type}</Badge> <span className="text-sm">{a.actor_name}</span></Td>
                <Td className="font-mono text-xs">{a.action}</Td><Td className="text-xs">{a.entity_type ? `${titleCase(a.entity_type)} ${a.entity_id?.slice(0, 8) || ""}` : "—"}</Td>
                <Td className="max-w-md truncate font-mono text-[11px] text-slate-500">{Object.keys(a.details || {}).length ? JSON.stringify(a.details) : ""}</Td><Td className="text-xs">{a.ip_address || "—"}</Td></tr>
            ))}
          </tbody></Table>
        )}
      </Card>
      {data && <div className="mt-3 flex items-center justify-between text-xs text-slate-500"><span>{data.total} entries</span><div className="flex gap-2"><Button size="sm" variant="outline" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</Button><Button size="sm" variant="outline" disabled={(page + 1) * 50 >= data.total} onClick={() => setPage(page + 1)}>Next</Button></div></div>}
    </div>
  );
}
