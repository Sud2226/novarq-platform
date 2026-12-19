"use client";
import { useRouter } from "next/navigation";
import { Bot } from "lucide-react";
import { api } from "@/lib/api";
import { PageHeader, useToast } from "@/components/ui";
import { EmployeeForm, emptyEmployee } from "@/components/employees/form";

export default function NewEmployee() {
  const router = useRouter();
  const toast = useToast();
  return (
    <div>
      <PageHeader title="Create Digital Employee" description="Define the bot's role, skills, schedule and permissions. It starts as a draft." icon={<Bot className="h-5 w-5" />} />
      <EmployeeForm initial={emptyEmployee} submitLabel="Create employee" onSubmit={async (d) => {
        const e = await api("/employees", { body: { ...d, responsibilities: d.responsibilities.filter(Boolean) } });
        toast(`${e.name} created`);
        router.push(`/employees/${e.id}`);
      }} />
    </div>
  );
}
