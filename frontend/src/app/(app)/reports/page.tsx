"use client";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis, Legend } from "recharts";
import { BarChart3, Download } from "lucide-react";
import { download } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { Button, Card, CardBody, CardHeader, Empty, Loading, PageHeader, Select, Stat, StatusBadge, Table, Tabs, Td, Th } from "@/components/ui";
import { fmtDate, inr, ms, titleCase } from "@/lib/utils";

const PALETTE = ["#2F6BFF", "#0A1530", "#10b981", "#f59e0b", "#8b5cf6", "#e11d48", "#06b6d4", "#64748b"];

export default function Reports() {
  const [days, setDays] = useState("30");
  const [tab, setTab] = useState("analytics");
  const { data: a, loading } = useApi<any>(`/reports/analytics?days=${days}`);
  const { data: reports } = useApi<any[]>("/reports");
  const { data: invoices } = useApi<any[]>(tab === "invoices" ? "/records/invoices" : null);
  const { data: leads } = useApi<any[]>(tab === "leads" ? "/records/leads" : null);
  return (
    <div>
      <PageHeader title="Reports & Analytics" description="Automation performance and the business records your bots produced." icon={<BarChart3 className="h-5 w-5" />}
        actions={<Select className="w-36" value={days} onChange={setDays} options={[{ value: "7", label: "Last 7 days" }, { value: "30", label: "Last 30 days" }, { value: "90", label: "Last 90 days" }, { value: "365", label: "Last year" }]} />} />
      <div className="mb-4"><Tabs value={tab} onChange={setTab} tabs={[{ value: "analytics", label: "Analytics" }, { value: "files", label: `Generated reports (${reports?.length ?? 0})` }, { value: "invoices", label: "Accounts payable ledger" }, { value: "leads", label: "CRM leads" }]} /></div>
      {tab === "analytics" && (loading || !a ? <Loading /> : (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <Stat label="Invoices posted" value={a.invoices.count} hint={inr(a.invoices.total_amount)} />
            <Stat label="GST input captured" value={inr(a.invoices.tax_amount)} tone="violet" />
            <Stat label="Documents reviewed by humans" value={a.documents_reviewed} tone="green" />
            <Stat label="Hours saved" value={a.hours_saved} tone="navy" />
          </div>
          <div className="grid gap-6 xl:grid-cols-2">
            <Card><CardHeader title="Executions by workflow" />
              <CardBody className="h-72">{a.by_workflow.length === 0 ? <Empty title="No executions in range" /> : (
                <ResponsiveContainer width="100%" height="100%"><BarChart data={a.by_workflow} layout="vertical" margin={{ left: 60 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#eef2f7" horizontal={false} /><XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} /><YAxis type="category" dataKey="workflow" tick={{ fontSize: 11 }} width={120} />
                  <Tooltip /><Legend wrapperStyle={{ fontSize: 12 }} /><Bar dataKey="succeeded" name="Succeeded" fill="#2F6BFF" stackId="a" /><Bar dataKey="executions" name="Total" fill="#cbd5e1" />
                </BarChart></ResponsiveContainer>)}
              </CardBody>
            </Card>
            <Card><CardHeader title="Documents by type" />
              <CardBody className="h-72">{a.documents_by_type.length === 0 ? <Empty title="No documents in range" /> : (
                <ResponsiveContainer width="100%" height="100%"><PieChart><Pie data={a.documents_by_type} dataKey="count" nameKey="type" outerRadius={100} label={(e: any) => titleCase(e.type)}>{a.documents_by_type.map((_: any, i: number) => <Cell key={i} fill={PALETTE[i % PALETTE.length]} />)}</Pie><Tooltip /></PieChart></ResponsiveContainer>)}
              </CardBody>
            </Card>
            <Card><CardHeader title="Emails by intent" />
              <CardBody className="h-64">{a.emails_by_intent.length === 0 ? <Empty title="No emails in range" /> : (
                <ResponsiveContainer width="100%" height="100%"><BarChart data={a.emails_by_intent}><CartesianGrid strokeDasharray="3 3" stroke="#eef2f7" vertical={false} /><XAxis dataKey="intent" tick={{ fontSize: 11 }} /><YAxis allowDecimals={false} tick={{ fontSize: 11 }} /><Tooltip /><Bar dataKey="count" fill="#0A1530" radius={[4, 4, 0, 0]} /></BarChart></ResponsiveContainer>)}
              </CardBody>
            </Card>
            <Card><CardHeader title="Workflow performance" />
              <Table><thead><tr><Th>Workflow</Th><Th>Runs</Th><Th>Success</Th><Th>Avg duration</Th></tr></thead><tbody>
                {a.by_workflow.map((w: any) => <tr key={w.workflow}><Td className="font-medium">{w.workflow}</Td><Td>{w.executions}</Td><Td>{w.success_rate != null ? `${w.success_rate}%` : "—"}</Td><Td>{ms(w.avg_duration_ms)}</Td></tr>)}
              </tbody></Table>
            </Card>
          </div>
        </div>
      ))}
      {tab === "files" && <Card>{(reports || []).length === 0 ? <Empty title="No reports yet" description="Run the Daily MIS workflow or ask Copilot to generate the monthly sales report." /> : (
        <Table><thead><tr><Th>Report</Th><Th>Summary</Th><Th>Generated</Th><Th></Th></tr></thead><tbody>
          {reports!.map((r) => <tr key={r.id}><Td><p className="font-medium">{r.name}</p><p className="text-xs text-slate-500">{r.filename}</p></Td>
            <Td className="text-xs text-slate-600">{Object.entries(r.summary || {}).slice(0, 5).map(([k, v]) => `${k}: ${v}`).join(" · ")}</Td><Td className="text-xs">{fmtDate(r.created_at)}</Td>
            <Td><Button size="sm" variant="outline" onClick={() => download(`/reports/${r.id}/download`, r.filename)}><Download className="h-3.5 w-3.5" />Excel</Button></Td></tr>)}
        </tbody></Table>)}</Card>}
      {tab === "invoices" && <Card>{(invoices || []).length === 0 ? <Empty title="No invoices posted" description="Invoices are posted after approval by the Invoice Automation workflow." /> : (
        <Table><thead><tr><Th>Invoice</Th><Th>Date</Th><Th>Vendor</Th><Th>GSTIN</Th><Th>Taxable</Th><Th>Tax</Th><Th>Total</Th><Th>Ledger ref</Th></tr></thead><tbody>
          {invoices!.map((v) => <tr key={v.id}><Td className="font-medium">{v.invoice_number}</Td><Td>{v.invoice_date}</Td><Td>{v.vendor_name}</Td><Td className="font-mono text-xs">{v.vendor_gstin}</Td><Td>{inr(v.subtotal)}</Td><Td>{inr(v.tax_amount)}</Td><Td className="font-semibold">{inr(v.total_amount)}</Td><Td><StatusBadge status={v.status} /> <span className="font-mono text-xs">{v.confirmation_ref}</span></Td></tr>)}
        </tbody></Table>)}</Card>}
      {tab === "leads" && <Card>{(leads || []).length === 0 ? <Empty title="No leads" description="Leads are created by the Customer Lead Automation workflow." /> : (
        <Table><thead><tr><Th>Lead</Th><Th>Company</Th><Th>Contact</Th><Th>Requirement</Th><Th>Score</Th><Th>Assigned</Th><Th>Status</Th></tr></thead><tbody>
          {leads!.map((l) => <tr key={l.id}><Td className="font-medium">{l.name}</Td><Td>{l.company || "—"}</Td><Td className="text-xs">{l.email}<br />{l.phone}</Td><Td className="max-w-xs text-xs">{l.requirement}</Td><Td>{l.score}</Td><Td>{l.assigned_to || "—"}</Td><Td><StatusBadge status={l.status} /></Td></tr>)}
        </tbody></Table>)}</Card>}
    </div>
  );
}
