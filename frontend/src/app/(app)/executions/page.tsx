"use client";
import Link from "next/link";
import { useState } from "react";
import { Activity } from "lucide-react";
import { useApi } from "@/lib/hooks";
import { Card, Empty, Loading, PageHeader, Select, StatusBadge, Table, Td, Th, Badge } from "@/components/ui";
import { fmtDate, ms, titleCase } from "@/lib/utils";

export default function Executions() {
  const [status, setStatus] = useState("");
  const [wf, setWf] = useState("");
  const { data: wfs } = useApi<any[]>("/workflows");
  const { data, loading } = useApi<any>(`/executions?limit=100${status ? `&status=${status}` : ""}${wf ? `&workflow_id=${wf}` : ""}`, { poll: 4000 });
  return (
    <div>
      <PageHeader title="Workflow Execution Monitor" description="Every run with its trigger, status and duration. Refreshes live." icon={<Activity className="h-5 w-5" />}
        actions={<div className="flex gap-2">
          <Select className="w-48" value={wf} onChange={setWf} placeholder="All workflows" options={(wfs || []).map((w) => ({ value: w.id, label: w.name }))} />
          <Select className="w-44" value={status} onChange={setStatus} placeholder="All statuses" options={["queued", "running", "waiting_approval", "succeeded", "failed", "cancelled"]} />
        </div>} />
      <Card>
        {loading ? <Loading /> : (data?.items || []).length === 0 ? <Empty title="No executions" description="Run a workflow or import an email to trigger one." /> : (
          <Table>
            <thead><tr><Th>Workflow</Th><Th>Trigger</Th><Th>Status</Th><Th>Started</Th><Th>Duration</Th><Th>Result / error</Th><Th></Th></tr></thead>
            <tbody>
              {data.items.map((x: any) => (
                <tr key={x.id} className="hover:bg-slate-50/60">
                  <Td className="font-medium text-navy-900">{x.workflow}</Td>
                  <Td><Badge>{titleCase(x.trigger_type)}</Badge></Td>
                  <Td><StatusBadge status={x.status} /></Td>
                  <Td className="text-xs">{fmtDate(x.started_at || x.created_at)}</Td>
                  <Td className="text-xs">{ms(x.duration_ms)}</Td>
                  <Td className="max-w-sm truncate text-xs text-slate-500">{x.error || x.outputs?.message || "—"}</Td>
                  <Td><Link className="text-sm font-medium text-electric-600" href={`/executions/${x.id}`}>Details</Link></Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>
      {data && <p className="mt-3 text-xs text-slate-500">{data.total} execution(s) total</p>}
    </div>
  );
}
