"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useApi } from "@/lib/api";
import { ActionButton, Card, Empty, ErrorBox, PageHead } from "@/components/ui";
import ContentPicker from "@/components/content-picker";
import { nice, Plat, social, Status } from "@/components/social";

export default function Publishing() {
  const router = useRouter();
  const [state, setState] = useState("all");
  const { data, error, reload } = useApi(`/api/social/publications?state=${state}`);
  const accounts = useApi("/api/social/accounts").data?.items.filter((a: any) => a.active);
  return (
    <>
      <PageHead title="Publishing studio" sub="Choose something you made, pick the accounts, adjust the text for each, then publish or schedule." />
      <ErrorBox error={error} />
      {accounts && !accounts.length && <div className="alert info">Connect at least one account before you post. <Link href="/accounts">Connect accounts</Link></div>}
      <ContentPicker onPick={async (source) => { const p = await social("publications", { source }); router.push(`/publish/${p.id}`); }} />
      <Card title="Your posts" actions={<div className="chips">{[["all", "All"], ["drafts", "Drafts"], ["planned", "Planned"], ["done", "Published"]].map(([k, l]) => <button key={k} className={`chip ${state === k ? "on" : ""}`} aria-pressed={state === k} onClick={() => setState(k)}>{l}</button>)}</div>}>
        {data && !data.items.length && <Empty>Nothing here yet.</Empty>}
        {data?.items.map((p: any) => (
          <div className="qrow" key={p.id}>
            <img src={p.thumb} alt="" loading="lazy" />
            <div><Link className="t" href={`/publish/${p.id}`}>{p.title}</Link><div className="small muted">{p.targets.length} {p.targets.length === 1 ? "account" : "accounts"}</div></div>
            <div className="row" style={{ gap: 5 }}>{p.targets.map((t: any) => <span key={t.id} title={t.account.name}><Plat name={t.account.platform} /></span>)}</div>
            <div className="col" style={{ gap: 4 }}>{p.targets.slice(0, 3).map((t: any) => <span key={t.id} className="small"><Status value={t.status} /> {nice(t.local)}</span>)}{p.targets.length > 3 && <span className="small muted">and {p.targets.length - 3} more</span>}</div>
            <div className="scene-tools"><Link className="btn sm" href={`/publish/${p.id}`}>Open</Link><ActionButton kind="sm ghost" onClick={async () => { const n = await social(`publications/${p.id}/duplicate`); router.push(`/publish/${n.id}`); }}>Duplicate</ActionButton>
              {p.targets.every((t: any) => ["draft", "cancelled", "failed"].includes(t.status)) && <ActionButton kind="sm ghost" confirm={`Delete "${p.title}"?`} onClick={async () => { await social(`publications/${p.id}`, undefined, "DELETE"); reload(); }}>Delete</ActionButton>}</div>
          </div>))}
      </Card>
    </>
  );
}
