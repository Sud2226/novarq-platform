import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  CalendarRange,
  Copy,
  Download,
  Eye,
  FileSpreadsheet,
  FileText,
  Image as ImageIcon,
  Loader2,
  Pencil,
  Plus,
  Redo2,
  RefreshCw,
  Save,
  Settings2,
  Table as TableIcon,
  Trash2,
  Undo2,
  X,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import ReactGridLayout, { useContainerWidth, type Layout, type LayoutItem } from "react-grid-layout";
import { Link, useBlocker, useNavigate, useParams } from "react-router-dom";
import { Badge, Button, ErrorBox, Input, Modal, Select, Spinner, cn, useToast } from "../components/ui";
import { api, download } from "../lib/api";
import { useAuth } from "../lib/auth";
import { DATE_PRESETS, labelToRange, resolvePreset, type DateRange } from "../lib/dates";
import { fmtCell, fmtDate, timeAgo } from "../lib/format";
import type { Dashboard, Dataset, FilterSpec, QueryResult, Runtime, Widget, WidgetType } from "../lib/types";
import { ConfigPanel } from "../widgets/ConfigPanel";
import { smartConfig } from "../widgets/defaults";
import { WIDGETS, WIDGET_MAP } from "../widgets/registry";
import { DataTable, WidgetView, type DrillEvent } from "../widgets/WidgetView";

const ROW_H = 72;
const uid = () => Math.random().toString(36).slice(2, 10) + Date.now().toString(36).slice(-4);
type Doc = { widgets: Widget[]; pages: string[] };
let draggingType: WidgetType | null = null;

export default function DashboardBuilder() {
  const { id } = useParams();
  const { user, can } = useAuth();
  const toast = useToast();
  const qc = useQueryClient();
  const nav = useNavigate();
  const canEdit = can("dashboards.edit");

  const dq = useQuery({ queryKey: ["dashboard", id], queryFn: () => api<Dashboard>(`/api/dashboards/${id}`) });
  const dsq = useQuery({ queryKey: ["datasets"], queryFn: () => api<Dataset[]>("/api/datasets") });

  const [meta, setMeta] = useState({ name: "", description: "", department: "General", is_published: false });
  const [doc, setDoc] = useState<Doc>({ widgets: [], pages: ["Page 1"] });
  const [past, setPast] = useState<Doc[]>([]);
  const [future, setFuture] = useState<Doc[]>([]);
  const [dirty, setDirty] = useState(false);
  const [page, setPage] = useState(0);
  const [mode, setMode] = useState<"edit" | "view">("view");
  const [selected, setSelected] = useState<string | null>(null);
  const [preset, setPreset] = useState("all");
  const [custom, setCustom] = useState<DateRange>({ start: null, end: null });
  const [anchorToData, setAnchorToData] = useState(true);
  const [cross, setCross] = useState<FilterSpec[]>([]);
  const [drill, setDrill] = useState<Widget | null>(null);
  const [exporting, setExporting] = useState<string | null>(null);
  const [renaming, setRenaming] = useState<number | null>(null);
  const canvasRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!dq.data) return;
    const d = dq.data;
    setMeta({ name: d.name, description: d.description, department: d.department, is_published: d.is_published });
    setDoc({ widgets: (d.widgets || []).map((w) => ({ ...w, layout: { x: 0, y: 0, w: 4, h: 3, ...(w.layout as Partial<Widget["layout"]>) } })), pages: d.pages.length ? d.pages : ["Page 1"] });
    setPreset(d.settings?.date_preset || "all");
    if (d.settings?.start || d.settings?.end) setCustom({ start: d.settings.start || null, end: d.settings.end || null });
    setPast([]);
    setFuture([]);
    setDirty(false);
    if (!d.widgets?.length && canEdit) setMode("edit");
  }, [dq.data, canEdit]);

  // --- history
  const commit = useCallback((next: Doc) => {
    setDoc((cur) => {
      setPast((p) => [...p.slice(-49), cur]);
      return next;
    });
    setFuture([]);
    setDirty(true);
  }, []);
  const undo = useCallback(() => {
    setPast((p) => {
      if (!p.length) return p;
      const prev = p[p.length - 1];
      setDoc((cur) => {
        setFuture((f) => [cur, ...f]);
        return prev;
      });
      setDirty(true);
      return p.slice(0, -1);
    });
  }, []);
  const redo = useCallback(() => {
    setFuture((f) => {
      if (!f.length) return f;
      const nxt = f[0];
      setDoc((cur) => {
        setPast((p) => [...p, cur]);
        return nxt;
      });
      setDirty(true);
      return f.slice(1);
    });
  }, []);

  useEffect(() => {
    if (mode !== "edit") return;
    const k = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement).tagName;
      if (["INPUT", "TEXTAREA", "SELECT"].includes(tag)) return;
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
        e.preventDefault();
        if (e.shiftKey) redo();
        else undo();
      } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "y") {
        e.preventDefault();
        redo();
      } else if ((e.key === "Delete" || e.key === "Backspace") && selected) {
        removeWidget(selected);
      }
    };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  });

  // warn on leaving with unsaved changes
  const blocker = useBlocker(({ currentLocation, nextLocation }) => dirty && currentLocation.pathname !== nextLocation.pathname);
  useEffect(() => {
    const h = (e: BeforeUnloadEvent) => {
      if (dirty) e.preventDefault();
    };
    window.addEventListener("beforeunload", h);
    return () => window.removeEventListener("beforeunload", h);
  }, [dirty]);

  // --- runtime filters
  const dsIds = useMemo(() => [...new Set(doc.widgets.map((w) => w.config.dataset_id).filter(Boolean))] as string[], [doc.widgets]);
  const details = useQueries({ queries: dsIds.map((d) => ({ queryKey: ["dataset", d], queryFn: () => api<Dataset>(`/api/datasets/${d}`) })) });
  const maxDate = useMemo(() => {
    let m: string | null = null;
    details.forEach((q) => q.data?.columns.forEach((c) => {
      const mx = c.data_type === "date" ? (c.stats?.max as string | undefined) : undefined;
      if (mx && (!m || mx > m)) m = mx;
    }));
    return m as string | null;
  }, [details]);
  const lastSync = useMemo(() => details.map((q) => q.data?.last_synced_at).filter(Boolean).sort().pop() as string | undefined, [details]);
  const fy = user?.organization.fiscal_year_start_month || 4;
  const range = useMemo(() => resolvePreset(preset, fy, anchorToData && maxDate ? new Date(maxDate) : new Date(), custom), [preset, fy, anchorToData, maxDate, custom]);
  const runtime: Runtime = useMemo(() => ({ date_range: range.start || range.end ? range : null, filters: cross }), [range, cross]);

  const onDrill = useCallback(
    (e: DrillEvent) => {
      if (e.grain) {
        const r = labelToRange(String(e.value), e.grain, fy);
        if (r) {
          setPreset("custom");
          setCustom(r);
          toast(`Drilled into ${e.value}`);
        }
        return;
      }
      setCross((c) => [...c.filter((x) => x.column !== e.column), { column: e.column, op: "eq", value: e.value }]);
      toast(`Filtered dashboard to ${e.column} = ${e.value}`);
    },
    [fy, toast],
  );

  // --- widget operations
  const pageWidgets = doc.widgets.filter((w) => w.page_index === page);
  const selectedW = doc.widgets.find((w) => w.id === selected) || null;
  const addWidget = (type: WidgetType, pos?: { x: number; y: number }) => {
    const def = WIDGET_MAP[type];
    const spot = pos || findSpot(pageWidgets, def.w, def.h);
    const lastDs = [...doc.widgets].reverse().find((w) => w.config.dataset_id)?.config.dataset_id || dsq.data?.[0]?.id;
    const w: Widget = {
      id: uid(), page_index: page, widget_type: type, title: def.label, description: "", dataset_id: null,
      config: type === "text" ? { content: "" } : {}, layout: { x: spot.x, y: spot.y, w: def.w, h: def.h },
    };
    commit({ ...doc, widgets: [...doc.widgets, w] });
    setSelected(w.id);
    if (lastDs && !["text", "image"].includes(type)) setPendingAutofill({ id: w.id, ds: lastDs });
  };
  // autofill the newest widget with the dataset used most recently (handled once ConfigPanel mounts)
  const [pendingAutofill, setPendingAutofill] = useState<{ id: string; ds: string } | null>(null);
  const updateWidget = (w: Widget) => commit({ ...doc, widgets: doc.widgets.map((x) => (x.id === w.id ? w : x)) });
  const removeWidget = (wid: string) => {
    commit({ ...doc, widgets: doc.widgets.filter((x) => x.id !== wid) });
    if (selected === wid) setSelected(null);
  };
  const duplicate = (w: Widget) => {
    const copy = { ...w, id: uid(), title: `${w.title} (copy)`, layout: { ...w.layout, y: w.layout.y + w.layout.h } };
    commit({ ...doc, widgets: [...doc.widgets, copy] });
    setSelected(copy.id);
  };
  const onLayoutChange = (layout: Layout) => {
    if (mode !== "edit") return;
    let changed = false;
    const widgets = doc.widgets.map((w) => {
      const l = layout.find((x) => x.i === w.id);
      if (!l || w.page_index !== page) return w;
      if (l.x !== w.layout.x || l.y !== w.layout.y || l.w !== w.layout.w || l.h !== w.layout.h) {
        changed = true;
        return { ...w, layout: { x: l.x, y: l.y, w: l.w, h: l.h } };
      }
      return w;
    });
    if (changed) commit({ ...doc, widgets });
  };
  const onDrop = (_layout: Layout, item: LayoutItem | undefined) => {
    if (draggingType && item) addWidget(draggingType, { x: item.x, y: item.y });
    draggingType = null;
  };

  // pages
  const addPage = () => {
    commit({ ...doc, pages: [...doc.pages, `Page ${doc.pages.length + 1}`] });
    setPage(doc.pages.length);
  };
  const removePage = (i: number) => {
    if (doc.pages.length <= 1) return;
    if (!confirmDelete(`Delete page “${doc.pages[i]}” and its ${doc.widgets.filter((w) => w.page_index === i).length} widget(s)?`)) return;
    commit({
      pages: doc.pages.filter((_, j) => j !== i),
      widgets: doc.widgets.filter((w) => w.page_index !== i).map((w) => ({ ...w, page_index: w.page_index > i ? w.page_index - 1 : w.page_index })),
    });
    setPage(Math.max(0, i - 1));
  };

  const save = useMutation({
    mutationFn: () =>
      api<Dashboard>(`/api/dashboards/${id}`, {
        method: "PUT",
        body: {
          ...meta,
          pages: doc.pages,
          settings: { date_preset: preset, ...(preset === "custom" ? custom : {}) },
          widgets: doc.widgets.map((w) => ({ ...w, dataset_id: w.config.dataset_id || null })),
          filters: [],
        },
      }),
    onSuccess: (d) => {
      setDirty(false);
      qc.setQueryData(["dashboard", id], d);
      qc.invalidateQueries({ queryKey: ["dashboards"] });
      toast("Dashboard saved");
    },
    onError: (e) => toast((e as Error).message, "error"),
  });

  const exportFile = async (kind: "xlsx" | "pdf" | "png-pdf") => {
    setExporting(kind);
    try {
      if (kind === "png-pdf") await exportVisualPdf(canvasRef.current!, meta.name, range, cross);
      else await download(`/api/dashboards/${id}/export/${kind}`, { body: { runtime, page_index: null } });
      toast("Export ready");
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setExporting(null);
    }
  };

  const refreshAll = () => {
    qc.invalidateQueries({ queryKey: ["widget-data"] });
    dsIds.forEach((d) => qc.invalidateQueries({ queryKey: ["dataset", d] }));
  };

  if (dq.isLoading || dsq.isLoading) return <Spinner label="Loading dashboard…" />;
  if (dq.error) return <div className="p-8"><ErrorBox error={dq.error} /></div>;
  const datasets = dsq.data || [];
  const editing = mode === "edit" && canEdit;

  return (
    <div className="flex min-h-screen flex-col">
      {/* top bar */}
      <div className="sticky top-0 z-30 border-b border-slate-200 bg-white">
        <div className="flex flex-wrap items-center gap-2 px-4 py-2.5">
          <Link to="/dashboards" className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100" aria-label="Back">
            <ArrowLeft className="size-4" />
          </Link>
          {editing ? (
            <Input value={meta.name} onChange={(e) => { setMeta({ ...meta, name: e.target.value }); setDirty(true); }} className="h-8 w-56 font-semibold" />
          ) : (
            <h1 className="truncate text-base font-semibold text-navy-900">{meta.name}</h1>
          )}
          <Badge tone="blue">{meta.department}</Badge>
          {dirty && <Badge tone="amber">Unsaved changes</Badge>}
          <div className="ml-auto flex flex-wrap items-center gap-1.5">
            {editing && (
              <>
                <Select className="h-8 w-36 text-xs" value={meta.department} onChange={(e) => { setMeta({ ...meta, department: e.target.value }); setDirty(true); }}>
                  {["General", "CEO", "Finance", "Sales", "Operations", "HR", "Marketing", "Procurement", "Inventory"].map((d) => (
                    <option key={d}>{d}</option>
                  ))}
                </Select>
                <Button size="sm" variant="ghost" onClick={undo} disabled={!past.length} title="Undo (Ctrl+Z)" icon={<Undo2 className="size-4" />} />
                <Button size="sm" variant="ghost" onClick={redo} disabled={!future.length} title="Redo (Ctrl+Y)" icon={<Redo2 className="size-4" />} />
              </>
            )}
            {canEdit && (
              <div className="flex rounded-lg border border-slate-200 p-0.5">
                <button onClick={() => setMode("edit")} className={cn("flex items-center gap-1 rounded-md px-2.5 py-1 text-xs font-medium", editing ? "bg-navy-900 text-white" : "text-slate-600")}>
                  <Pencil className="size-3.5" /> Edit
                </button>
                <button onClick={() => { setMode("view"); setSelected(null); }} className={cn("flex items-center gap-1 rounded-md px-2.5 py-1 text-xs font-medium", !editing ? "bg-navy-900 text-white" : "text-slate-600")}>
                  <Eye className="size-3.5" /> Preview
                </button>
              </div>
            )}
            <ExportMenu busy={exporting} onPick={exportFile} />
            {canEdit && (
              <Button size="sm" onClick={() => save.mutate()} loading={save.isPending} disabled={!dirty} icon={<Save className="size-4" />}>
                Save
              </Button>
            )}
          </div>
        </div>
        {/* filter bar */}
        <div className="flex flex-wrap items-center gap-2 border-t border-slate-100 bg-slate-50/70 px-4 py-2 text-xs">
          <CalendarRange className="size-4 text-slate-400" />
          <Select className="h-8 w-48 text-xs" value={preset} onChange={(e) => { setPreset(e.target.value); setDirty(editing || dirty); }} aria-label="Date range">
            {DATE_PRESETS.map((p) => (
              <option key={p.key} value={p.key}>
                {p.label}
              </option>
            ))}
          </Select>
          {preset === "custom" ? (
            <>
              <Input type="date" className="h-8 w-36 text-xs" value={custom.start || ""} onChange={(e) => setCustom({ ...custom, start: e.target.value || null })} />
              <span className="text-slate-400">to</span>
              <Input type="date" className="h-8 w-36 text-xs" value={custom.end || ""} onChange={(e) => setCustom({ ...custom, end: e.target.value || null })} />
            </>
          ) : (
            range.start && <span className="text-slate-500">{fmtDate(range.start)} – {fmtDate(range.end)}</span>
          )}
          {preset !== "all" && preset !== "custom" && (
            <label className="flex items-center gap-1 text-slate-500" title="Relative ranges count back from the latest date in your data instead of today">
              <input type="checkbox" className="accent-brand-600" checked={anchorToData} onChange={(e) => setAnchorToData(e.target.checked)} /> relative to latest data
            </label>
          )}
          {cross.map((f) => (
            <span key={f.column} className="inline-flex items-center gap-1 rounded-full bg-brand-600 px-2.5 py-1 font-medium text-white">
              {f.column}: {String(f.value)}
              <button onClick={() => setCross(cross.filter((x) => x !== f))} aria-label="Remove filter">
                <X className="size-3" />
              </button>
            </span>
          ))}
          {(cross.length > 0 || preset !== "all") && (
            <button className="text-brand-700 hover:underline" onClick={() => { setCross([]); setPreset("all"); }}>
              Reset filters
            </button>
          )}
          <div className="ml-auto flex items-center gap-2 text-slate-500">
            <span title={lastSync ? fmtDate(lastSync, true) : ""}>Data updated {timeAgo(lastSync)}</span>
            <button onClick={refreshAll} className="rounded p-1 hover:bg-slate-200" title="Refresh all widgets" aria-label="Refresh">
              <RefreshCw className="size-3.5" />
            </button>
          </div>
        </div>
        {/* pages */}
        <div className="flex items-center gap-1 overflow-x-auto px-4">
          {doc.pages.map((p, i) => (
            <div key={i} className={cn("group -mb-px flex items-center border-b-2 text-sm", i === page ? "border-brand-600 text-brand-700" : "border-transparent text-slate-500")}>
              {renaming === i ? (
                <input
                  autoFocus
                  defaultValue={p}
                  className="w-28 rounded border border-brand-300 px-1 py-0.5 text-sm"
                  onBlur={(e) => { const pages = [...doc.pages]; pages[i] = e.target.value || p; commit({ ...doc, pages }); setRenaming(null); }}
                  onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLInputElement).blur()}
                />
              ) : (
                <button className="px-3 py-2 font-medium" onClick={() => setPage(i)} onDoubleClick={() => editing && setRenaming(i)}>
                  {p}
                </button>
              )}
              {editing && doc.pages.length > 1 && i === page && (
                <button onClick={() => removePage(i)} className="mr-1 rounded p-0.5 text-slate-400 hover:text-red-600" aria-label="Delete page">
                  <X className="size-3" />
                </button>
              )}
            </div>
          ))}
          {editing && (
            <button onClick={addPage} className="ml-1 flex items-center gap-1 rounded px-2 py-1 text-xs font-medium text-slate-500 hover:bg-slate-100">
              <Plus className="size-3.5" /> Page
            </button>
          )}
        </div>
      </div>

      <div className="flex flex-1">
        {editing && <Library onAdd={(t) => addWidget(t)} />}
        <div className="min-w-0 flex-1 bg-slate-100/60 p-3 sm:p-4" onClick={() => setSelected(null)}>
          <Canvas
            canvasRef={canvasRef}
            pageWidgets={pageWidgets}
            editing={editing}
            canEdit={canEdit}
            runtime={runtime}
            selected={selected}
            onDrill={onDrill}
            onSelect={setSelected}
            onDuplicate={duplicate}
            onRemove={removeWidget}
            onData={setDrill}
            onLayoutChange={onLayoutChange}
            onDrop={onDrop}
          />
        </div>
        {editing && selectedW && (
          <aside className="w-80 shrink-0 border-l border-slate-200 bg-white">
            <div className="sticky top-[150px] h-[calc(100vh-150px)]">
              <AutofillOnMount pending={pendingAutofill} widget={selectedW} datasets={datasets} onDone={() => setPendingAutofill(null)} onChange={updateWidget} />
              <ConfigPanel key={selectedW.id} widget={selectedW} datasets={datasets} onChange={updateWidget} onClose={() => setSelected(null)} />
            </div>
          </aside>
        )}
      </div>

      <DrillModal widget={drill} runtime={runtime} onClose={() => setDrill(null)} />
      <Modal
        open={blocker.state === "blocked"}
        onClose={() => blocker.reset?.()}
        title="Leave without saving?"
        footer={
          <>
            <Button variant="secondary" onClick={() => blocker.reset?.()}>Stay</Button>
            <Button variant="danger" onClick={() => blocker.proceed?.()}>Discard changes</Button>
          </>
        }
      >
        <p className="text-sm text-slate-600">You have unsaved changes to this dashboard.</p>
      </Modal>
      {!canEdit && dq.data && dq.data.widget_count === 0 && (
        <div className="p-6 text-center text-sm text-slate-500">
          <button onClick={() => nav("/dashboards")}>Back to dashboards</button>
        </div>
      )}
    </div>
  );
}

function Canvas({ canvasRef, pageWidgets, editing, canEdit, runtime, selected, onDrill, onSelect, onDuplicate, onRemove, onData, onLayoutChange, onDrop }: {
  canvasRef: React.RefObject<HTMLDivElement | null>; pageWidgets: Widget[]; editing: boolean; canEdit: boolean; runtime: Runtime; selected: string | null;
  onDrill: (e: DrillEvent) => void; onSelect: (id: string) => void; onDuplicate: (w: Widget) => void; onRemove: (id: string) => void; onData: (w: Widget) => void;
  onLayoutChange: (l: Layout) => void; onDrop: (l: Layout, item: LayoutItem | undefined) => void;
}) {
  const { width, containerRef, mounted } = useContainerWidth();
  const stacked = !editing && width < 700;
  return (
          <div ref={containerRef as React.RefObject<HTMLDivElement>}>
            <div ref={canvasRef} className="min-h-[60vh] rounded-xl">
              {pageWidgets.length === 0 && (
                <div className="flex min-h-[50vh] flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-300 bg-white/60 p-8 text-center">
                  <Settings2 className="mb-2 size-8 text-slate-300" />
                  <div className="font-medium text-navy-900">This page is empty</div>
                  <p className="mt-1 max-w-sm text-sm text-slate-500">
                    {editing ? "Drag a component from the library on the left, or click it to add it here." : canEdit ? "Switch to Edit to add charts and KPI cards." : "Nothing has been added to this page yet."}
                  </p>
                </div>
              )}
              {mounted && stacked && (
                <div className="flex flex-col gap-3">
                  {[...pageWidgets].sort((a, b) => a.layout.y - b.layout.y || a.layout.x - b.layout.x).map((w) => (
                    <div key={w.id} style={{ height: Math.max(2, w.layout.h) * ROW_H }}>
                      <WidgetCard w={w} runtime={runtime} editing={false} selected={false} onDrill={onDrill} onSelect={() => {}} onDuplicate={() => {}} onRemove={() => {}} onData={() => onData(w)} />
                    </div>
                  ))}
                </div>
              )}
              {mounted && !stacked && (pageWidgets.length > 0 || editing) && (
                <ReactGridLayout
                  width={width}
                  layout={pageWidgets.map((w) => ({ i: w.id, ...w.layout, minW: 2, minH: 2 }))}
                  gridConfig={{ cols: 12, rowHeight: ROW_H, margin: [14, 14], containerPadding: [0, 0] }}
                  dragConfig={{ enabled: editing, handle: ".drag-handle", cancel: ".no-drag" }}
                  resizeConfig={{ enabled: editing, handles: ["se"] }}
                  dropConfig={{ enabled: editing, defaultItem: { w: 4, h: 3 } }}
                  onLayoutChange={onLayoutChange}
                  onDrop={onDrop}
                  className={cn(editing && pageWidgets.length === 0 && "min-h-[40vh]")}
                >
                  {pageWidgets.map((w) => (
                    <div key={w.id}>
                      <WidgetCard
                        w={w}
                        runtime={runtime}
                        editing={editing}
                        selected={selected === w.id}
                        onDrill={editing ? undefined : onDrill}
                        onSelect={() => onSelect(w.id)}
                        onDuplicate={() => onDuplicate(w)}
                        onRemove={() => onRemove(w.id)}
                        onData={() => onData(w)}
                      />
                    </div>
                  ))}
                </ReactGridLayout>
              )}
            </div>
          </div>
  );
}

/** First free top-left position on a 12-column grid where a w×h widget fits. */
function findSpot(ws: Widget[], w: number, h: number) {
  const maxY = ws.reduce((m, x) => Math.max(m, x.layout.y + x.layout.h), 0);
  const hit = (x: number, y: number) => ws.some((o) => x < o.layout.x + o.layout.w && x + w > o.layout.x && y < o.layout.y + o.layout.h && y + h > o.layout.y);
  for (let y = 0; y <= maxY; y++) for (let x = 0; x + w <= 12; x++) if (!hit(x, y)) return { x, y };
  return { x: 0, y: maxY };
}

function confirmDelete(msg: string) {
  return window.confirm(msg);
}

function AutofillOnMount({ pending, widget, datasets, onDone, onChange }: { pending: { id: string; ds: string } | null; widget: Widget; datasets: Dataset[]; onDone: () => void; onChange: (w: Widget) => void }) {
  useEffect(() => {
    if (!pending || pending.id !== widget.id) return;
    const d = datasets.find((x) => x.id === pending.ds);
    onDone();
    if (!d) return;
    onChange({ ...widget, dataset_id: d.id, config: smartConfig(widget.widget_type, d, widget.config) });
  }, [pending, widget, datasets, onDone, onChange]);
  return null;
}

function Library({ onAdd }: { onAdd: (t: WidgetType) => void }) {
  const groups = ["Metrics", "Charts", "Tables", "Content"] as const;
  return (
    <aside className="hidden w-56 shrink-0 border-r border-slate-200 bg-white md:block">
      <div className="sticky top-[150px] max-h-[calc(100vh-150px)] overflow-y-auto p-3 scrollbar-thin">
        <div className="mb-2 px-1 text-[11px] font-semibold uppercase tracking-wider text-slate-500">Components</div>
        <p className="mb-3 px-1 text-[11px] leading-snug text-slate-400">Drag onto the canvas or click to add.</p>
        {groups.map((g) => (
          <div key={g} className="mb-3">
            <div className="mb-1 px-1 text-[11px] font-medium text-slate-400">{g}</div>
            <div className="grid grid-cols-2 gap-1.5">
              {WIDGETS.filter((w) => w.group === g).map((w) => (
                <button
                  key={w.type}
                  draggable
                  unselectable="on"
                  onDragStart={(e) => {
                    draggingType = w.type;
                    e.dataTransfer.setData("text/plain", w.type);
                  }}
                  onDragEnd={() => setTimeout(() => (draggingType = null), 50)}
                  onClick={() => onAdd(w.type)}
                  title={w.hint}
                  className="flex cursor-grab flex-col items-center gap-1 rounded-lg border border-slate-200 bg-white px-1 py-2 text-[11px] font-medium text-slate-600 transition hover:border-brand-300 hover:bg-brand-50 hover:text-brand-700 active:cursor-grabbing"
                >
                  <w.icon className="size-4" />
                  <span className="text-center leading-tight">{w.label}</span>
                </button>
              ))}
            </div>
          </div>
        ))}
      </div>
    </aside>
  );
}

function WidgetCard({ w, runtime, editing, selected, onDrill, onSelect, onDuplicate, onRemove, onData }: {
  w: Widget; runtime: Runtime; editing: boolean; selected: boolean; onDrill?: (e: DrillEvent) => void; onSelect: () => void; onDuplicate: () => void; onRemove: () => void; onData: () => void;
}) {
  const def = WIDGET_MAP[w.widget_type];
  const chromeless = w.widget_type === "text" || w.widget_type === "image";
  return (
    <div
      onClick={(e) => { e.stopPropagation(); if (editing) onSelect(); }}
      className={cn(
        "group relative flex h-full flex-col overflow-hidden rounded-xl border bg-white transition",
        selected ? "border-brand-500 ring-2 ring-brand-500/25" : "border-slate-200",
        editing && !selected && "hover:border-brand-300",
      )}
    >
      <div className={cn("flex items-start gap-2 px-3.5 pt-3", editing && "drag-handle cursor-move")}>
        <div className="min-w-0 flex-1">
          {(!chromeless || editing) && <div className="truncate text-[13px] font-semibold text-navy-900">{w.title || def.label}</div>}
          {w.description && <div className="truncate text-[11px] text-slate-500">{w.description}</div>}
        </div>
        <div className={cn("no-drag absolute right-2 top-2 z-10 flex items-center gap-0.5 rounded-lg bg-white/95 p-0.5 shadow-sm ring-1 ring-slate-200 transition", selected ? "opacity-100" : "opacity-0 group-hover:opacity-100")}>
          {!chromeless && w.config.dataset_id && (
            <IconBtn label="View underlying data" onClick={onData}>
              <TableIcon className="size-3.5" />
            </IconBtn>
          )}
          {editing && (
            <>
              <IconBtn label="Configure" onClick={onSelect}><Settings2 className="size-3.5" /></IconBtn>
              <IconBtn label="Duplicate" onClick={onDuplicate}><Copy className="size-3.5" /></IconBtn>
              <IconBtn label="Delete" onClick={onRemove} danger><Trash2 className="size-3.5" /></IconBtn>
            </>
          )}
        </div>
      </div>
      <div className={cn("min-h-0 flex-1 px-3.5 pb-3 pt-1.5", editing && "pointer-events-none")}>
        <WidgetView widget={w} runtime={runtime} onDrill={onDrill} />
      </div>
    </div>
  );
}

function IconBtn({ children, label, onClick, danger }: { children: React.ReactNode; label: string; onClick: () => void; danger?: boolean }) {
  return (
    <button
      title={label}
      aria-label={label}
      onMouseDown={(e) => e.stopPropagation()}
      onClick={(e) => { e.stopPropagation(); onClick(); }}
      className={cn("rounded p-1 text-slate-400 hover:bg-slate-100", danger ? "hover:text-red-600" : "hover:text-slate-700")}
    >
      {children}
    </button>
  );
}

function ExportMenu({ busy, onPick }: { busy: string | null; onPick: (k: "xlsx" | "pdf" | "png-pdf") => void }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="relative">
      <Button size="sm" variant="secondary" onClick={() => setOpen((o) => !o)} icon={busy ? <Loader2 className="size-4 animate-spin" /> : <Download className="size-4" />}>
        Export
      </Button>
      {open && (
        <>
          <div className="fixed inset-0 z-40" onClick={() => setOpen(false)} />
          <div className="absolute right-0 z-50 mt-1 w-64 rounded-xl border border-slate-200 bg-white p-1 shadow-xl">
            {[
              { k: "png-pdf" as const, icon: ImageIcon, t: "PDF (visual snapshot)", d: "Exactly what you see on this page" },
              { k: "pdf" as const, icon: FileText, t: "PDF report", d: "All pages: KPIs, charts and data tables" },
              { k: "xlsx" as const, icon: FileSpreadsheet, t: "Excel workbook", d: "One sheet per widget with the data" },
            ].map((o) => (
              <button key={o.k} onClick={() => { setOpen(false); onPick(o.k); }} className="flex w-full items-start gap-2.5 rounded-lg p-2 text-left hover:bg-slate-50">
                <o.icon className="mt-0.5 size-4 text-brand-600" />
                <div>
                  <div className="text-sm font-medium text-navy-900">{o.t}</div>
                  <div className="text-xs text-slate-500">{o.d}</div>
                </div>
              </button>
            ))}
            <p className="px-2 pb-1 pt-1 text-[11px] text-slate-400">Exports use the current date range and filters.</p>
          </div>
        </>
      )}
    </div>
  );
}

function DrillModal({ widget, runtime, onClose }: { widget: Widget | null; runtime: Runtime; onClose: () => void }) {
  const q = useQuery({
    queryKey: ["drill", widget?.id, widget?.config, runtime],
    enabled: !!widget,
    queryFn: () =>
      api<QueryResult>("/api/widget-data", {
        body: { widget_type: "table", config: { dataset_id: widget!.config.dataset_id, filters: widget!.config.filters, date_column: widget!.config.date_column, limit: 500 }, runtime },
      }),
  });
  return (
    <Modal open={!!widget} onClose={onClose} title={`Underlying records · ${widget?.title || ""}`} wide="xl">
      {q.isLoading && <Spinner />}
      {q.error && <ErrorBox error={q.error} />}
      {q.data && (
        <>
          <p className="mb-3 text-xs text-slate-500">
            {q.data.total_rows?.toLocaleString()} matching records from <b>{q.data.dataset_name}</b> (version {q.data.dataset_version}), with the dashboard and widget filters applied.
          </p>
          <div className="h-[60vh] rounded-lg border border-slate-200">
            <DataTable res={q.data} compact />
          </div>
        </>
      )}
    </Modal>
  );
}

async function exportVisualPdf(el: HTMLElement, name: string, range: DateRange, cross: FilterSpec[]) {
  const [{ toPng }, { jsPDF }] = await Promise.all([import("html-to-image"), import("jspdf")]);
  const png = await toPng(el, { pixelRatio: 2, backgroundColor: "#f1f5f9", cacheBust: true });
  const img = new Image();
  img.src = png;
  await img.decode();
  const pdf = new jsPDF({ orientation: "landscape", unit: "pt", format: "a4" });
  const pw = pdf.internal.pageSize.getWidth();
  const ph = pdf.internal.pageSize.getHeight();
  const margin = 28;
  pdf.setFontSize(16);
  pdf.setTextColor(11, 27, 63);
  pdf.text(name, margin, margin + 6);
  pdf.setFontSize(9);
  pdf.setTextColor(100, 116, 139);
  const filt = [range.start || range.end ? `Date: ${range.start || "…"} to ${range.end || "…"}` : "All dates", ...cross.map((c) => `${c.column} = ${fmtCell(c.value)}`)].join(" · ");
  pdf.text(`${filt} · Generated ${new Date().toLocaleString()}`, margin, margin + 22);
  const top = margin + 34;
  const w = pw - margin * 2;
  const scale = w / img.width;
  const sliceH = (ph - top - margin) / scale; // source px per page
  let y = 0;
  let first = true;
  while (y < img.height) {
    const h = Math.min(sliceH, img.height - y);
    const c = document.createElement("canvas");
    c.width = img.width;
    c.height = h;
    c.getContext("2d")!.drawImage(img, 0, y, img.width, h, 0, 0, img.width, h);
    if (!first) pdf.addPage();
    pdf.addImage(c.toDataURL("image/png"), "PNG", margin, first ? top : margin, w, h * scale);
    first = false;
    y += h;
  }
  pdf.save(`${name.replace(/\s+/g, "_")}.pdf`);
}
