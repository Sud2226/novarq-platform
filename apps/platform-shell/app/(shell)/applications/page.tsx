"use client";
import { AppRow } from "@/components/AppRow";
import { Empty, ErrorLine, Loading, PageHeader } from "@/components/ui";
import { useApi } from "@/lib/hooks";
import type { MyApp } from "@/lib/types";

export default function ApplicationsPage() {
  const { data, error, loading, reload } = useApi<MyApp[]>("/auth/me/apps");
  return (
    <>
      <PageHeader title="Applications" lead="Every application you have access to, with your access level and its current status." />
      {loading && !data ? <Loading /> : <ErrorLine message={error} />}
      {data && data.length === 0 && <Empty title="No applications yet">An administrator decides which applications you can open.</Empty>}
      <ul className="space-y-3">{data?.map((a) => <AppRow key={a.slug} app={a} onChange={reload} />)}</ul>
    </>
  );
}
