"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { api, fmtDate, fmtNum, useApi } from "@/lib/api";
import { ActionButton, Badge, Card, Empty, ErrorBox, PageHead } from "@/components/ui";
import { Basis, GEO, Score, SOURCE, Spark } from "@/components/trends";

export default function Topic() {
  const { id } = useParams<{ id: string }>();
  const d = useApi(`/api/trends/topics/${id}`);
  const t = d.data;
  if (!t) return <><ErrorBox error={d.error} />{d.loading && <div className="skeleton" />}</>;
  const series: Record<string, any[]> = {};
  for (const m of t.metrics) (series[`${m.source}|${m.metric}|${m.geo}`] ??= []).push(m);
  return (
    <>
      <PageHead title={t.title} sub={`${t.category_label}${t.era ? ` · ${t.era}` : ""} · found ${fmtDate(t.first_seen)}`} actions={<Link className="btn primary" href={`/trends/studio?topic=${id}`}>Create content</Link>} />
      <ErrorBox error={d.error} />
      {t.sensitive_reason && <div className="alert bad row gap"><span>Marked sensitive: {t.sensitive_reason}. It isn&apos;t recommended.</span><ActionButton kind="sm" confirm="Clear this mark? Only do this if the topic is safe for your brand." onClick={async () => { await api(`/api/trends/topics/${id}`, { method: "PATCH", json: { clear_sensitive: true } }); d.reload(); }}>Clear the mark</ActionButton></div>}
      <div className="grid g2">
        <Card title="Viral potential" actions={<ActionButton kind="sm" onClick={async () => { await api(`/api/trends/topics/${id}/score`, { method: "POST" }); d.reload(); }}>Recalculate</ActionButton>}>
          <Score score={t.score} band={t.band} adjustment={t.adjustment} />
          <p className="small muted">{t.measured_share}% of this score is measured. The rest is a rule, an estimate or missing data. It isn&apos;t a prediction.</p>
          {t.parts.map((p: any) => (
            <div key={p.key} className="part"><div className="row"><span>{p.label} <span className="muted small">{p.weight}%</span></span><span className="right"><b>{Math.round(p.value)}</b> <Basis value={p.basis} /></span></div>
              <div className="meter"><i style={{ width: `${p.value}%` }} /></div><div className="small muted">{p.note}</div></div>
          ))}
        </Card>
        <div>
          <Card title="What to do with it">
            <dl className="facts">
              <dt>Why it&apos;s getting attention</dt><dd>{t.why ? <>{t.why} <Basis value="ai_estimate" /></> : "Not explained yet. See the sources below."}</dd>
              <dt>Angle</dt><dd>{t.angle} <Basis value={t.angle_basis} /></dd>
              {t.audience && <><dt>Audience</dt><dd>{t.audience} <Basis value="ai_estimate" /></dd></>}
              <dt>Growth</dt><dd>{t.growth.text}</dd>
              <dt>Competition</dt><dd>{t.competition.level}{t.competition.note && ` · ${t.competition.note}`}</dd>
              <dt>When to post</dt><dd>{t.window.text}<div className="small muted">{t.window.note}</div></dd>
              <dt>Hashtags</dt><dd>{t.hashtags.join(" ")}</dd>
            </dl>
          </Card>
          <Card title="Measured history">
            {!Object.keys(series).length ? <Empty>No measurements.</Empty> : Object.entries(series).map(([k, ms]) => {
              const [source, metric, geo] = k.split("|");
              return <div className="row gap" key={k} style={{ marginBottom: 10 }}><div className="grow"><b>{fmtNum(ms[ms.length - 1].value)}</b> {metric.replace(/_/g, " ")}<div className="small muted">{SOURCE[source] ?? source} · {GEO[geo] ?? geo} · {fmtDate(ms[ms.length - 1].at)}</div></div>{source !== "youtube" && <Spark points={ms.map((m) => m.value)} />}</div>;
            })}
          </Card>
        </div>
      </div>
      <Card title="Sources">
        {t.sources.map((s: any) => <div key={`${s.source}${s.url}${s.title}`} style={{ marginBottom: 10 }}>{s.url ? <a href={s.url} target="_blank" rel="noreferrer">{s.title || s.url}</a> : s.title} <Badge value={SOURCE[s.source] ?? s.source} tone="muted" /><div className="small muted">{s.publisher} · {GEO[s.geo] ?? s.geo} · seen {fmtDate(s.last_seen)}</div></div>)}
      </Card>
    </>
  );
}
