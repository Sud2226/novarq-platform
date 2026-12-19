import { AgGridReact } from "ag-grid-react";
import type { ColDef, IDatasource, GridReadyEvent } from "ag-grid-community";
import { themeQuartz } from "ag-grid-community";
import { useCallback, useMemo, useRef } from "react";

export const gridTheme = themeQuartz.withParams({
  fontSize: 13, headerFontWeight: 600, headerBackgroundColor: "#f1f5f9", accentColor: "#2563eb", spacing: 6,
  borderColor: "#e2e8f0", wrapperBorderRadius: 10,
});

const fmt = (v: any) => (typeof v === "number" && !Number.isInteger(v) ? v.toLocaleString("en-IN", { maximumFractionDigits: 4 }) : v);

/** Client-side grid for small result sets (previews). */
export function StaticGrid({ columns, rows, height = 420 }: { columns: { name: string; dtype?: string }[]; rows: any[]; height?: number }) {
  const defs = useMemo<ColDef[]>(() => columns.map((c) => ({
    field: c.name, headerName: c.name, headerTooltip: c.dtype, valueFormatter: (p) => fmt(p.value),
    sortable: true, filter: true, resizable: true, minWidth: 110,
  })), [columns]);
  return (
    <div style={{ height }}>
      <AgGridReact theme={gridTheme} columnDefs={defs} rowData={rows} enableCellTextSelection
        defaultColDef={{ flex: 1 }} autoSizeStrategy={{ type: "fitCellContents" }} />
    </div>
  );
}

/** Server-paged grid (infinite row model): the browser holds only visible blocks, never the dataset. */
export function ServerGrid({ sheetId, columns, search, height = 560, onTotal }: {
  sheetId: string; columns: { name: string; dtype: string }[]; search: string; height?: number; onTotal?: (n: number) => void;
}) {
  const ref = useRef<AgGridReact>(null);
  const defs = useMemo<ColDef[]>(() => [
    { field: "__source_row", headerName: "Row #", width: 90, pinned: "left", sortable: true, cellClass: "text-slate-400 tabular-nums" },
    ...columns.map<ColDef>((c) => ({ field: c.name, headerName: c.name, headerTooltip: c.dtype, sortable: true, resizable: true, minWidth: 120, valueFormatter: (p) => fmt(p.value) })),
  ], [columns]);
  const datasource = useMemo<IDatasource>(() => ({
    getRows: async (p) => {
      const s = p.sortModel[0];
      const q = new URLSearchParams({ offset: String(p.startRow), limit: String(p.endRow - p.startRow) });
      if (s) { q.set("sort", s.colId); q.set("desc", String(s.sort === "desc")); }
      if (search) q.set("search", search);
      try {
        const r = await fetch(`/api/sheets/${sheetId}/rows?${q}`).then((x) => x.json());
        onTotal?.(r.total);
        p.successCallback(r.rows, r.total);
      } catch { p.failCallback(); }
    },
  }), [sheetId, search]); // eslint-disable-line react-hooks/exhaustive-deps
  const onReady = useCallback((e: GridReadyEvent) => e.api.setGridOption("datasource", datasource), [datasource]);
  return (
    <div style={{ height }}>
      <AgGridReact key={sheetId + search} ref={ref} theme={gridTheme} columnDefs={defs} rowModelType="infinite" cacheBlockSize={200}
        maxBlocksInCache={20} onGridReady={onReady} enableCellTextSelection />
    </div>
  );
}
