"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useApi } from "@/lib/api";
import { ActionButton, Card, Empty, ErrorBox, PageHead } from "@/components/ui";
import { Dialog } from "@/components/studio";
import { nice, Plat, PostActions, PostRow, social, Status, Who } from "@/components/social";
import Slots from "@/components/slots";

const DOW = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const add = (iso: string, n: number) => new Date(Date.parse(`${iso}T00:00:00Z`) + n * 864e5).toISOString().slice(0, 10);
const weekday = (iso: string) => (new Date(`${iso}T00:00:00Z`).getUTCDay() + 6) % 7;
const long = (iso: string, o: Intl.DateTimeFormatOptions) => new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-IN", { timeZone: "UTC", ...o });

export default function CalendarPage() {
  const router = useRouter();
  const [view, setView] = useState("month");
  const [day, setDay] = useState(new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" }));
  const [platform, setPlatform] = useState("");
  const [open, setOpen] = useState<any>(null);
  const first = view === "month" ? add(`${day.slice(0, 7)}-01`, -weekday(`${day.slice(0, 7)}-01`)) : view === "week" ? add(day, -weekday(day)) : day;
  const span = view === "month" ? (weekday(`${day.slice(0, 7)}-01`) + new Date(Date.UTC(+day.slice(0, 4), +day.slice(5, 7), 0)).getUTCDate() > 35 ? 42 : 35) : view === "week" ? 7 : 1;
  const days = Array.from({ length: span }, (_, i) => add(first, i));
  const { data, error, reload } = useApi(`/api/social/calendar?from=${days[0]}&to=${days[span - 1]}`, { poll: 30000 });
  const items = (data?.items ?? []).filter((x: any) => !platform || x.account.platform === platform);
  const on = (d: string) => items.filter((x: any) => x.local?.startsWith(d));
  const move = (n: number) => setDay(view === "month" ? new Date(Date.UTC(+day.slice(0, 4), +day.slice(5, 7) - 1 + n, 1)).toISOString().slice(0, 10) : add(day, n * (view === "week" ? 7 : 1)));
  const title = view === "month" ? long(day, { month: "long", year: "numeric" }) : view === "week" ? `${long(days[0], { day: "numeric", month: "short" })} to ${long(days[6], { day: "numeric", month: "short", year: "numeric" })}` : long(day, { weekday: "long", day: "numeric", month: "long" });
  const event = (x: any) => <button key={x.id} className={`evt ${x.status}`} onClick={() => setOpen(x)} title={`${x.title}, ${x.account.name}`}><Plat name={x.account.platform} /><span>{nice(x.local, false)}</span><span className="x">{x.title}</span></button>;
  return (
    <>
      <PageHead title="Publishing calendar" sub={`Every planned and published post on all your accounts. Times are in ${(data?.timezone ?? "Asia/Kolkata").replace("_", " ")}.`} actions={<Link className="btn primary" href="/publish">New post</Link>} />
      <ErrorBox error={error} />
      <Card>
        <div className="row gap" style={{ marginBottom: 14 }}>
          <button className="btn sm" aria-label="Earlier" onClick={() => move(-1)}>←</button><button className="btn sm" onClick={() => setDay(data?.today ?? day)}>Today</button><button className="btn sm" aria-label="Later" onClick={() => move(1)}>→</button>
          <h2 className="grow">{title}</h2>
          <div className="chips">{["month", "week", "day"].map((v) => <button key={v} className={`chip ${view === v ? "on" : ""}`} aria-pressed={view === v} onClick={() => setView(v)}>{v[0].toUpperCase() + v.slice(1)}</button>)}</div>
          <select value={platform} aria-label="Platform" style={{ width: 150 }} onChange={(e) => setPlatform(e.target.value)}><option value="">All platforms</option><option value="instagram">Instagram</option><option value="youtube">YouTube</option><option value="facebook">Facebook</option></select>
        </div>
        {view === "day" ? (on(day).length ? on(day).map((x: any) => <PostRow key={x.id} x={x} onDone={reload} />) : <Empty>Nothing planned for this day.</Empty>) : <>
          <div className={`cal2 ${view}`}>
            {DOW.map((d) => <span key={d} className="dow">{d}</span>)}
            {days.map((d) => <div key={d} className={`cell ${view === "month" && d.slice(0, 7) !== day.slice(0, 7) ? "out" : ""} ${d === data?.today ? "today" : ""}`}><span className="n">{+d.slice(8)}</span>{on(d).slice(0, view === "month" ? 4 : 30).map(event)}{view === "month" && on(d).length > 4 && <button className="btn sm ghost" onClick={() => { setDay(d); setView("day"); }}>{on(d).length - 4} more</button>}</div>)}
          </div>
          <div className="agenda">{!items.length && <Empty>Nothing planned here.</Empty>}{days.filter((d) => on(d).length).map((d) => <div key={d} style={{ marginBottom: 14 }}><b className="small">{long(d, { weekday: "short", day: "numeric", month: "short" })}</b><div className="col" style={{ marginTop: 6 }}>{on(d).map(event)}</div></div>)}</div>
        </>}
      </Card>
      <details className="more"><summary>Weekly slots for the nostalgia series</summary><Slots onChange={reload} /></details>
      {open && <Dialog title={open.title} onClose={() => setOpen(null)}>
        <div className="row gap" style={{ marginBottom: 14, alignItems: "flex-start" }}>{open.thumb && <img src={open.thumb} alt="" style={{ width: 120, borderRadius: 10 }} />}<div className="col"><Who a={open.account} sm /><span><Status value={open.status} /> {nice(open.local)}</span><span className="small muted">{open.format_label}</span>{open.error && <span className="field-err">{open.error}</span>}</div></div>
        <PostActions x={open} onDone={() => { setOpen(null); reload(); }} />
        <div className="scene-tools" style={{ marginTop: 10 }}><Link className="btn sm" href={open.link}>{open.publication_id ? "Edit or see details" : "Open the reel"}</Link>{open.publication_id && <ActionButton kind="sm ghost" onClick={async () => { const n = await social(`publications/${open.publication_id}/duplicate`); router.push(`/publish/${n.id}`); }}>Duplicate</ActionButton>}</div>
      </Dialog>}
    </>
  );
}
