"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, useApi } from "@/lib/api";
import { Card, Empty, ErrorBox } from "@/components/ui";
import { EXAMPLES, FormatCards, money, ProjectTiles, useOptions } from "@/components/studio";

export default function Home() {
  const router = useRouter();
  const [idea, setIdea] = useState("");
  const [format, setFormat] = useState("reel");
  const { data, error } = useApi("/api/studio/projects?page_size=8");
  const o = useOptions();
  const pending = useApi<any[]>("/api/reels?status=pending_approval").data?.length ?? 0;
  const spend = useApi("/api/studio/spending").data;
  const notices = useApi<any[]>("/api/social/notices");
  const off = o ? (["text", "image", "voice"] as const).filter((k) => !o.providers[k].ready) : [];
  const start = () => { sessionStorage.setItem("tm_idea", idea); router.push(`/create?format=${format}`); };
  return (
    <>
      <section className="home-hero">
        <h1>Turn Your Ideas Into Extraordinary Content With AI.</h1>
        <p>Describe your idea. Build your story. Create professional videos and images with AI.</p>
      </section>
      <ErrorBox error={error} />
      <form onSubmit={(e) => { e.preventDefault(); start(); }}>
        <div className="prompt">
          <label htmlFor="idea">What would you like to create today?</label>
          <textarea id="idea" value={idea} maxLength={4000} placeholder={EXAMPLES[0]} onChange={(e) => setIdea(e.target.value)} />
          <div className="prompt-foot">
            <span className="small muted">Any subject, in any language</span>
            <button className="btn primary" disabled={idea.trim().length < 3}>Start Creating</button>
          </div>
        </div>
        <div className="chips" style={{ marginTop: 12 }}>{EXAMPLES.map((x) => <button type="button" className="chip" key={x} onClick={() => setIdea(x)}>{x}</button>)}</div>
        <FormatCards value={format} onChange={setFormat} />
      </form>
      {(notices.data ?? []).map((n) => <div key={n.id} className={`alert ${n.tone}`}><span className="row gap" style={{ justifyContent: "space-between" }}><span>{n.link ? <Link href={n.link}>{n.text}</Link> : n.text}</span><button className="btn sm ghost" onClick={async () => { await api(`/api/social/notices/${n.id}/read`, { method: "POST" }); notices.reload(); }}>Got it</button></span></div>)}
      {off.length > 0 && <div className="alert warn">Not connected yet: {off.map((k) => ({ text: "writing", image: "pictures", voice: "voice" })[k]).join(", ")}. <Link href="/settings/ai">See what to add</Link></div>}
      {pending > 0 && <div className="alert info">{pending} {pending === 1 ? "video is" : "videos are"} waiting for approval. <Link href="/approvals">Review now</Link></div>}
      {spend && <Link href="/spending" className="integ-link" style={{ marginBottom: 18 }}><span className="grow"><b>Spent on AI services: {money(spend.total_usd)}</b><div className="small muted">{money(spend.month_usd)} this month, {money(spend.today_usd)} today</div></span><span className="muted">See details ›</span></Link>}
      <Card title="Recent projects" actions={<Link className="btn sm" href="/projects">All projects</Link>}>
        {data && !data.items.length ? <Empty>Your projects will appear here. Start with an idea above{o?.samples?.length ? <>, or <Link href="/projects">open a sample</Link></> : ""}.</Empty> : <ProjectTiles items={data?.items ?? []} />}
      </Card>
    </>
  );
}
