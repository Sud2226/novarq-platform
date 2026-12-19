"use client";
import { Check, CreditCard } from "lucide-react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Card, CardBody, CardHeader, Loading, Notice, PageHeader, useToast } from "@/components/ui";
import { cn, inr } from "@/lib/utils";

function Meter({ label, used, max }: { label: string; used: number; max: number }) {
  const pct = Math.min(100, Math.round((100 * used) / Math.max(1, max)));
  return (
    <div>
      <div className="mb-1 flex justify-between text-sm"><span className="text-slate-600">{label}</span><span className="font-medium tabular-nums">{used.toLocaleString()} / {max.toLocaleString()}</span></div>
      <div className="h-2 overflow-hidden rounded-full bg-slate-100"><div className={cn("h-full rounded-full", pct > 90 ? "bg-rose-500" : pct > 70 ? "bg-amber-400" : "bg-electric-500")} style={{ width: `${pct}%` }} /></div>
    </div>
  );
}

export default function Billing() {
  const { data, reload } = useApi<any>("/billing");
  const { can, refresh } = useAuth();
  const toast = useToast();
  if (!data) return <Loading />;
  const plan = data.plans.find((p: any) => p.key === data.current_plan);
  return (
    <div>
      <PageHeader title="Subscription & Billing" description="Plan limits are enforced on digital employees, users, executions and documents." icon={<CreditCard className="h-5 w-5" />} />
      <Notice tone="amber">Payment collection is not connected yet (Razorpay/Stripe integration is on the roadmap). Plan changes here apply limits immediately without charging.</Notice>
      {plan && (
        <Card className="mt-6">
          <CardHeader title={`Current plan: ${plan.name}`} description={`${inr(plan.price_monthly_inr)} / month`} />
          <CardBody className="grid gap-5 md:grid-cols-2">
            <Meter label="Executions this month" used={data.usage.executions} max={plan.max_executions_month} />
            <Meter label="Documents this month" used={data.usage.documents} max={plan.max_documents_month} />
            <Meter label="Digital employees" used={data.usage.digital_employees} max={plan.max_digital_employees} />
            <Meter label="Users" used={data.usage.users} max={plan.max_users} />
          </CardBody>
        </Card>
      )}
      <div className="mt-6 grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {data.plans.map((p: any) => (
          <Card key={p.key} className={cn("flex flex-col p-5", p.key === data.current_plan && "ring-2 ring-electric-500")}>
            <div className="flex items-center justify-between"><p className="font-semibold text-navy-900">{p.name}</p>{p.key === data.current_plan && <Badge tone="blue">Current</Badge>}</div>
            <p className="mt-2 text-2xl font-semibold">{p.price_monthly_inr ? inr(p.price_monthly_inr) : "Free"}<span className="text-sm font-normal text-slate-500">{p.price_monthly_inr ? "/mo" : ""}</span></p>
            <ul className="mt-4 flex-1 space-y-1.5 text-sm text-slate-600">
              {[`${p.max_digital_employees} digital employees`, `${p.max_users} users`, `${p.max_executions_month.toLocaleString()} executions / month`, `${p.max_documents_month.toLocaleString()} documents / month`, ...p.features].map((x) => <li key={x} className="flex gap-2"><Check className="mt-0.5 h-4 w-4 shrink-0 text-electric-500" />{x}</li>)}
            </ul>
            {can("billing.manage") && p.key !== data.current_plan && <Button className="mt-4" variant="outline" onClick={async () => { try { await api("/billing/plan", { body: { plan: p.key } }); toast(`Switched to ${p.name}`); reload(true); refresh(); } catch (e: any) { toast(e.message, "err"); } }}>Switch to {p.name}</Button>}
          </Card>
        ))}
      </div>
    </div>
  );
}
