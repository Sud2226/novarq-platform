export type Org = { id: string; name: string; slug: string; fiscal_year_start_month: number; currency: string; timezone: string; data_region?: string; retention_days?: number | null };
export type User = { id: string; email: string; full_name: string; role: string; permissions: string[]; is_active: boolean; last_login_at?: string; organization: Org };

export type DataType = "date" | "number" | "integer" | "boolean" | "string";
export type SemanticType = "date" | "currency" | "numeric" | "categorical" | "text" | "boolean" | "identifier";
export type Column = { name: string; data_type: DataType; semantic_type: SemanticType; is_primary_key?: boolean; stats?: Record<string, unknown>; missing?: number; invalid?: number; distinct?: number };

export type QualityIssue = { severity: "warning" | "error"; column: string | null; type: string; count: number; message: string };
export type Quality = {
  score: number; rows: number; columns: number; missing_cells: number; invalid_cells: number; duplicate_rows: number; duplicate_keys: number;
  null_keys: number; completeness: number; validity: number; uniqueness: number; issues: QualityIssue[];
  missing_by_column: Record<string, number>; invalid_by_column: Record<string, number>;
};

export type Row = Record<string, unknown>;

export type ChangeSummary = {
  mode: string; rows_before: number; rows_after: number; rows_in_file: number; added: number; updated: number; unchanged: number; removed: number;
  missing_from_file: number; duplicates_in_file: number; duplicates_skipped: number; validation_failures?: number; new_columns?: string[];
  previous_version?: number | null; current_version?: number; restored_from?: number; null_key_rows_dropped?: number;
  validation_issues?: QualityIssue[];
  samples: { added: Row[]; updated: { key: Row; changes: Record<string, { old: unknown; new: unknown }> }[]; removed: Row[]; duplicates: Row[] };
};

export type Dataset = {
  id: string; name: string; description: string; primary_key: string[]; current_version: number; row_count: number; column_count: number;
  quality_score: number | null; last_synced_at: string | null; created_at: string; updated_at: string; columns: Column[];
  quality?: Quality | null; latest_change?: ChangeSummary; calculated_fields?: CalcField[];
};
export type CalcField = { id: string; name: string; expression: string; kind: string };

export type DatasetVersion = {
  id: string; version: number; mode: string; row_count: number; source_filename: string | null; sheet_name: string | null;
  change_summary: ChangeSummary; created_at: string; created_by: string | null; quality_score: number | null; schema: Column[];
};

export type DatasetMatch = { dataset_id: string; name: string; score: number; matched_columns: number; primary_key: string[]; suggested_mode: "merge" | "append"; current_version: number; row_count: number; unmatched_columns: string[] };
export type UploadSheet = { name: string; rows: number; header_row: number; columns: Column[]; preview: Row[]; quality: Quality; suggested_primary_key: string[]; matches: DatasetMatch[] };
export type UploadResult = { id: string; filename: string; size_bytes: number; format: string; sheets: UploadSheet[] };

export type Dimension = { column: string; grain?: string | null; alias?: string };
export type Measure = { column?: string | null; agg: string; expression?: string; alias?: string };
export type FilterSpec = { column: string; op: string; value: unknown; dataset_id?: string };

export type WidgetType =
  | "kpi" | "bar" | "hbar" | "line" | "area" | "pie" | "donut" | "stacked_bar" | "stacked_area" | "scatter" | "funnel" | "waterfall"
  | "heatmap" | "gauge" | "progress" | "table" | "pivot" | "text" | "image";

export type WidgetConfig = {
  dataset_id?: string; dimensions?: Dimension[]; measures?: Measure[]; filters?: FilterSpec[]; sort?: { field: string; dir: string }[];
  limit?: number; columns?: string[]; date_column?: string; compare?: string; format?: "number" | "currency" | "percent"; target?: number;
  palette?: string; color?: string; show_labels?: boolean; show_legend?: boolean; smooth?: boolean; content?: string; url?: string; fit?: string;
};

export type Widget = {
  id: string; page_index: number; widget_type: WidgetType; title: string; description: string; dataset_id?: string | null;
  config: WidgetConfig; layout: { x: number; y: number; w: number; h: number };
};

export type Dashboard = {
  id: string; name: string; description: string; department: string; pages: string[]; settings: { date_preset?: string; start?: string; end?: string };
  is_published: boolean; created_at: string; updated_at: string; widget_count: number; dataset_ids: string[]; widgets?: Widget[];
  filters?: { id: string; filter_type: string; dataset_id: string | null; column: string | null; config: Record<string, unknown> }[];
};

export type QueryColumn = { name: string; role: "dimension" | "measure" | "column"; source?: string | null; data_type: string; grain?: string | null; agg?: string; semantic_type?: string };
export type QueryResult = {
  columns: QueryColumn[]; rows: Row[]; row_count: number; total_rows?: number; previous?: Row[]; previous_range?: { start: string; end: string };
  dataset_version?: number; dataset_name?: string; last_synced_at?: string; sql?: string;
};

export type Runtime = { date_range?: { start?: string | null; end?: string | null } | null; filters: FilterSpec[] };
