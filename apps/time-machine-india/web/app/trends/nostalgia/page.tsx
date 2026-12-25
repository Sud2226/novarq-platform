"use client";

import { useState } from "react";
import { api, useApi } from "@/lib/api";
import { ActionButton, Card, PageHead } from "@/components/ui";
import { TopicList } from "@/components/trends";

export default function Nostalgia() {
  const s = useApi("/api/trends/settings");
  const [cat, setCat] = useState("");
  const [title, setTitle] = useState("");
  const [n, setN] = useState(0);
  return (
    <>
      <PageHead title="Nostalgia trends" sub="Old memories getting fresh attention, and anniversaries coming up." />
      <Card title="Add a topic yourself">
        <div className="row gap">
          <input aria-label="Topic" placeholder="For example: Doordarshan signature tune" value={title} onChange={(e) => setTitle(e.target.value)} style={{ maxWidth: 420 }} />
          <ActionButton kind="primary" disabled={title.trim().length < 3} onClick={async () => { const t = await api("/api/trends/topics", { method: "POST", json: { title } }); window.location.assign(window.location.pathname.replace(/nostalgia\/?$/, `topic/${t.id}`)); }}>Add topic</ActionButton>
        </div>
      </Card>
      <div className="row gap" style={{ marginBottom: 14 }}>
        <select aria-label="Category" value={cat} onChange={(e) => { setCat(e.target.value); setN(n + 1); }} style={{ maxWidth: 320 }}>
          <option value="">All categories</option>
          {Object.entries(s.data?.categories ?? {}).filter(([k]) => k !== "other").map(([k, l]) => <option key={k} value={k}>{String(l)}</option>)}
        </select>
      </div>
      <TopicList key={n} title="Getting attention now" view="nostalgia" extra={cat ? `&category=${cat}` : ""} empty="Nothing in this category yet." />
      <TopicList title="Anniversaries in the next days" view="anniversaries" empty="No Indian anniversaries found for the next few days." size={10} />
    </>
  );
}
