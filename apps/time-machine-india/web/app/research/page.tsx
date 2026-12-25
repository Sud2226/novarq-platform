"use client";

import { useMemo, useState } from "react";
import { api, useApi } from "@/lib/api";
import { ActionButton, Badge, Card, Empty, ErrorBox, PageHead } from "@/components/ui";

const SCOPE_LABEL: Record<string, string> = {
  national: "National", mumbai: "Mumbai-specific", regional: "Regional",
  international_in_india: "International → popular in India", global: "Global (not India-specific)",
};

export default function Research() {
  const [year, setYear] = useState<number | null>(null);
  const [category, setCategory] = useState("");
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const params = new URLSearchParams();
  if (year) params.set("year", String(year));
  if (category) params.set("category", category);
  if (status) params.set("status", status);
  if (q) params.set("q", q);
  const facts = useApi<any[]>(`/api/facts?${params}`);
  const tl = useApi("/api/timeline");
  const prov = useApi("/api/system/providers");
  const [showAdd, setShowAdd] = useState(false);

  const yearStats = useMemo(() => {
    const out: Record<number, { verified: number; total: number }> = {};
    for (const y of tl.data?.years ?? []) {
      let v = 0, t = 0;
      for (const [key, n] of Object.entries(y.counts as Record<string, number>)) {
        if (category && !key.startsWith(category + ":")) continue;
        t += n;
        if (key.endsWith(":verified")) v += n;
      }
      out[y.year] = { verified: v, total: t };
    }
    return out;
  }, [tl.data, category]);
  const maxV = Math.max(1, ...Object.values(yearStats).map((s) => s.verified));
  const reload = () => { facts.reload(); tl.reload(); };

  return (
    <>
      <PageHead title="Research & timeline" sub="Only verified facts (with sources) can appear in scripts. Candidates are leads, not facts."
        actions={<button className="btn" onClick={() => setShowAdd(!showAdd)}>{showAdd ? "Close" : "+ Add fact"}</button>} />
      <ErrorBox error={facts.error || tl.error} />
      <Card title="Timeline explorer · 2000–2017">
        <div className="years">
          {Array.from({ length: 18 }, (_, i) => 2000 + i).map((y) => (
            <div key={y} className={`year ${year === y ? "on" : ""}`} onClick={() => setYear(year === y ? null : y)}>
              <b>{String(y).slice(2)}</b>
              <span>{yearStats[y]?.verified ?? 0}✓ / {yearStats[y]?.total ?? 0}</span>
              <div className="bar" style={{ width: `${(100 * (yearStats[y]?.verified ?? 0)) / maxV}%`, opacity: yearStats[y]?.verified ? 1 : 0.15 }} />
            </div>
          ))}
        </div>
        <div className="row gap" style={{ marginTop: 14 }}>
          <div className="chips">
            {["", ...(tl.data?.categories ?? [])].map((c: string) => (
              <button key={c || "all"} className={`chip ${category === c ? "on" : ""}`} onClick={() => setCategory(c)}>{c || "all categories"}</button>
            ))}
          </div>
          <select value={status} onChange={(e) => setStatus(e.target.value)} style={{ width: 180 }}>
            <option value="">any status</option><option value="verified">verified</option><option value="source_checked">source checked</option>
            <option value="candidate">candidate</option><option value="rejected">rejected</option>
          </select>
          <input placeholder="Search…" value={q} onChange={(e) => setQ(e.target.value)} style={{ width: 220 }} />
        </div>
      </Card>

      {showAdd && <AddFact onDone={() => { setShowAdd(false); reload(); }} />}
      <ProposePanel engine={prov.data?.llm?.engine} onDone={reload} defaultYear={year ?? 2005} defaultCategory={category || "technology"} />

      <Card title={`${facts.data?.length ?? 0} facts${year ? ` touching ${year}` : ""}`}>
        {!facts.data?.length ? <Empty>No facts match. Add one or ask the AI research studio for sourced candidates.</Empty> : (
          <div className="grid g2">{facts.data.map((f) => <FactCard key={f.id} f={f} onChange={reload} />)}</div>
        )}
      </Card>
    </>
  );
}

function FactCard({ f, onChange }: { f: any; onChange: () => void }) {
  const yr = f.year_end && f.year_end !== f.year ? `${f.year}–${f.year_end}` : f.year;
  const sc = f.source_check;
  return (
    <div className="fact">
      <div className="row gap"><b className="mono">{yr}</b><Badge value={f.status} /><Badge value={SCOPE_LABEL[f.scope] ?? f.scope} tone="info" /><span className="muted small">{f.category}</span></div>
      <h4>{f.title}</h4>
      <p style={{ margin: "0 0 8px" }}>{f.claim}</p>
      {f.narration && <p className="small muted" style={{ margin: "0 0 8px" }}>Script line: “{f.narration}”</p>}
      {f.verification_note && <p className="small" style={{ margin: "0 0 8px", color: "var(--warn)" }}>Note: {f.verification_note}</p>}
      <div className="src">
        {(f.sources ?? []).length === 0 ? <span className="muted">No sources yet — cannot be verified.</span> :
          f.sources.map((s: any) => (
            <div key={s.url}>↗ <a href={s.url} target="_blank" rel="noreferrer">{s.publisher || new URL(s.url).hostname}: {s.title || s.url}</a></div>
          ))}
      </div>
      {sc?.results && (
        <div className="small" style={{ marginTop: 8 }}>
          Source check {sc.ok ? <Badge value="passed" tone="good" /> : <Badge value="needs review" tone="warn" />}
          {sc.results.map((r: any) => (
            <div key={r.url} className="muted">{r.status ?? r.error} · matched {r.matched?.length ?? 0}/{sc.terms.length} key terms {r.missing?.length ? `(missing: ${r.missing.join(", ")})` : ""}</div>
          ))}
        </div>
      )}
      {f.verified_by && <div className="small muted" style={{ marginTop: 6 }}>Verified by {f.verified_by}</div>}
      <div className="row gap" style={{ marginTop: 10 }}>
        <ActionButton kind="sm" onClick={async () => { await api(`/api/facts/${f.id}/check-sources`, { method: "POST" }); onChange(); }} disabled={!f.sources?.length}>Check sources</ActionButton>
        {f.status !== "verified" && (
          <ActionButton kind="sm good" disabled={!f.sources?.length} onClick={async () => {
            const editor = window.prompt("Your name (recorded as the verifying editor). Only verify after reading the sources.");
            if (!editor) return;
            await api(`/api/facts/${f.id}/verify`, { method: "POST", json: { editor } });
            onChange();
          }}>Verify</ActionButton>
        )}
        {f.status !== "rejected" && (
          <ActionButton kind="sm danger" onClick={async () => {
            const note = window.prompt("Reason for rejecting?") ?? "";
            await api(`/api/facts/${f.id}/reject`, { method: "POST", json: { editor: "editor", note } });
            onChange();
          }}>Reject</ActionButton>
        )}
      </div>
    </div>
  );
}

function AddFact({ onDone }: { onDone: () => void }) {
  const [v, setV] = useState<any>({ year: 2005, category: "technology", scope: "national", title: "", headline: "", claim: "", narration: "", memory_line: "", sources: "" });
  const set = (k: string) => (e: any) => setV({ ...v, [k]: e.target.value });
  return (
    <Card title="Add a fact (starts as a candidate)">
      <div className="form f4">
        <label>Year<input type="number" value={v.year} onChange={set("year")} /></label>
        <label>Year end (optional)<input type="number" value={v.year_end ?? ""} onChange={set("year_end")} /></label>
        <label>Category<select value={v.category} onChange={set("category")}>
          {["fashion", "technology", "games", "social", "mumbai", "food", "nightlife", "movies", "television", "music"].map((c) => <option key={c}>{c}</option>)}
        </select></label>
        <label>Scope<select value={v.scope} onChange={set("scope")}>{Object.entries(SCOPE_LABEL).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>
      </div>
      <div className="form f2" style={{ marginTop: 12 }}>
        <label>Title<input value={v.title} onChange={set("title")} /></label>
        <label>On-screen headline (≤4 words)<input value={v.headline} onChange={set("headline")} /></label>
      </div>
      <div className="form" style={{ marginTop: 12 }}>
        <label>Claim — one checkable sentence with dates/numbers exactly as the source states<textarea value={v.claim} onChange={set("claim")} /></label>
        <label>Script line (may only use facts from the claim)<input value={v.narration} onChange={set("narration")} /></label>
        <label>Memory line (editorial colour, no new facts)<input value={v.memory_line} onChange={set("memory_line")} /></label>
        <label>Source URLs (one per line)<textarea value={v.sources} onChange={set("sources")} /></label>
      </div>
      <div className="row gap" style={{ marginTop: 12 }}>
        <ActionButton kind="primary" onClick={async () => {
          await api("/api/facts", { method: "POST", json: {
            ...v, year: Number(v.year), year_end: v.year_end ? Number(v.year_end) : null,
            sources: v.sources.split("\n").map((s: string) => s.trim()).filter(Boolean).map((url: string) => ({ url, accessed: new Date().toISOString().slice(0, 10) })),
          } });
          onDone();
        }}>Save candidate</ActionButton>
      </div>
    </Card>
  );
}

function ProposePanel({ engine, onDone, defaultYear, defaultCategory }: { engine?: string; onDone: () => void; defaultYear: number; defaultCategory: string }) {
  const [year, setYear] = useState(defaultYear);
  const [cat, setCat] = useState(defaultCategory);
  const [scope, setScope] = useState("");
  const [msg, setMsg] = useState("");
  const offline = engine === "offline";
  return (
    <Card title="AI research studio">
      {offline ? (
        <p className="muted" style={{ margin: 0 }}>Needs <span className="mono">ANTHROPIC_API_KEY</span> or <span className="mono">OPENAI_API_KEY</span>. AI proposals always arrive as unverified candidates with source links for an editor to check.</p>
      ) : (
        <div className="row gap">
          <input type="number" value={year} min={2000} max={2017} onChange={(e) => setYear(Number(e.target.value))} style={{ width: 100 }} />
          <input value={cat} onChange={(e) => setCat(e.target.value)} style={{ width: 160 }} placeholder="category" />
          <input value={scope} onChange={(e) => setScope(e.target.value)} style={{ width: 220 }} placeholder="scope focus, e.g. Mumbai" />
          <ActionButton kind="primary" onClick={async () => {
            const r = await api<any[]>("/api/research/propose", { method: "POST", json: { year, category: cat, scope_hint: scope } });
            setMsg(`${r.length} candidate(s) added — check their sources, then verify.`);
            onDone();
          }}>Propose sourced candidates</ActionButton>
          {msg && <span className="muted small">{msg}</span>}
        </div>
      )}
    </Card>
  );
}
