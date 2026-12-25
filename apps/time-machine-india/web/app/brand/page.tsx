"use client";

import { useState } from "react";
import { api, useApi } from "@/lib/api";
import { ActionButton, Badge, Card, Empty, ErrorBox, PageHead } from "@/components/ui";
import { Select, Upload } from "@/components/studio";

const NEW = { name: "", tagline: "", tone: "", colors: ["#ffffff", "#a996fb"], logo_id: null, logo_position: "top_right", is_default: false };

export default function Brand() {
  const { data, error, reload } = useApi<any[]>("/api/studio/brands");
  const [b, setB] = useState<any>(null);
  const set = (k: string, v: any) => setB({ ...b, [k]: v });
  return (
    <>
      <PageHead title="Brand kit" sub="Logo and colours to put on videos, slides and pictures." actions={!b && <button className="btn primary" onClick={() => setB(NEW)}>Add a brand</button>} />
      <ErrorBox error={error} />
      {b && <Card title={b.id ? `Edit ${b.name}` : "New brand"}>
        <div className="form f2">
          <label>Name<input value={b.name} maxLength={120} onChange={(e) => set("name", e.target.value)} /></label><label>Tagline<input value={b.tagline} maxLength={200} onChange={(e) => set("tagline", e.target.value)} /></label>
          <label>How the brand speaks<textarea value={b.tone} maxLength={600} onChange={(e) => set("tone", e.target.value)} /></label>
          <div className="form f2"><label>Text colour<input type="color" value={b.colors[0]} onChange={(e) => set("colors", [e.target.value, ...b.colors.slice(1)])} /></label><label>Accent colour<input type="color" value={b.colors[1] ?? "#a996fb"} onChange={(e) => set("colors", [b.colors[0], e.target.value])} /></label></div>
          <div className="row gap">{b.logo && <img src={b.logo} alt="Logo" style={{ maxHeight: 60, maxWidth: 160 }} />}<Upload accept="image/*" fields={{ role: "logo" }} onDone={(m) => setB({ ...b, logo_id: m.id, logo: m.url })}>{b.logo ? "Change the logo" : "Upload a logo"}</Upload><span className="small muted">A PNG with a transparent background works best</span></div>
          <Select label="Logo position" value={b.logo_position} options={{ top_left: "Top left", top_right: "Top right", bottom_left: "Bottom left", bottom_right: "Bottom right" }} onChange={(v) => set("logo_position", v)} />
        </div>
        <label className="check" style={{ margin: "12px 0" }}><input type="checkbox" checked={b.is_default} onChange={(e) => set("is_default", e.target.checked)} />Use for every new project</label>
        <div className="row gap"><ActionButton kind="primary" disabled={!b.name.trim()} onClick={async () => { const { id, logo: _l, ...json } = b; await api(`/api/studio/brands${id ? `/${id}` : ""}`, { method: id ? "PUT" : "POST", json }); setB(null); reload(); }}>Save</ActionButton><button className="btn ghost" onClick={() => setB(null)}>Cancel</button></div>
      </Card>}
      {data && !data.length && !b && <Empty>No brands yet. Projects work without one.</Empty>}
      <div className="tiles">{data?.map((x) => <Card key={x.id} title={x.name} actions={x.is_default && <Badge value="default" tone="good" />}>
        <div className="frame contain" style={{ marginBottom: 10 }}>{x.logo ? <img src={x.logo} alt={`${x.name} logo`} style={{ padding: 16 }} /> : <span className="small">No logo</span>}</div>
        <div className="row gap">{x.colors.map((c: string) => <span key={c} title={c} style={{ width: 22, height: 22, borderRadius: 6, background: c, border: "1px solid var(--line)" }} />)}</div>
        {x.tagline && <p className="small muted">{x.tagline}</p>}
        <div className="scene-tools" style={{ marginTop: 10 }}><button className="btn sm" onClick={() => setB(x)}>Edit</button><ActionButton kind="sm ghost" confirm={`Delete ${x.name}? Finished videos keep their logo.`} onClick={async () => { await api(`/api/studio/brands/${x.id}`, { method: "DELETE" }); reload(); }}>Delete</ActionButton></div>
      </Card>)}</div>
    </>
  );
}
