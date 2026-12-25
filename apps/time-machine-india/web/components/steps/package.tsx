"use client";

import { Card, Empty } from "@/components/ui";
import { ProjectTiles, useProject } from "@/components/studio";

export default function Package() {
  const { p } = useProject();
  return <Card title="Everything from this idea"><p className="small muted" style={{ marginTop: 0 }}>Each piece uses the approved brief{p.research_status === "approved" && " and facts"} and can be changed by itself. Captions are written with the story of each piece.</p>
    {p.children.length ? <ProjectTiles items={p.children} /> : <Empty>Approve the brief to create the pieces.</Empty>}</Card>;
}
