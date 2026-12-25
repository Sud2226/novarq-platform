"use client";

import { useApi } from "@/lib/api";
import { Card, Empty, ErrorBox, PageHead } from "@/components/ui";
import Create from "@/components/create";
import { ProjectTiles } from "@/components/studio";

export default function StudioHome({ title, sub, format, empty, step, long }: { title: string; sub: string; format: string; empty: string; step?: string; long?: boolean }) {
  const { data, error } = useApi(`/api/studio/projects?format=${format}&page_size=24${long ? "&min_seconds=120" : ""}`);
  const items = (data?.items ?? []).filter((p: any) => !step || p.scene_count > 0).map((p: any) => (step ? { ...p, step } : p));
  return (
    <>
      <PageHead title={title} sub={sub} />
      <ErrorBox error={error} />
      <Create only={format} long={long} />
      <div style={{ height: 24 }} />
      <Card title={step ? "Stories you can open" : "Your projects"}>{data && !items.length ? <Empty>{empty}</Empty> : <ProjectTiles items={items} />}</Card>
    </>
  );
}
