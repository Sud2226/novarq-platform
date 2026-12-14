export interface ColumnProfile {
  name: string; original_name?: string; dtype: string; logical_type: string; semantic_type: string | null;
  null_count: number; distinct_estimate: number; examples: string[];
}
export interface SheetInfo {
  id: string; dataset_id: string; name: string; position: number; header_row: number; row_count: number; column_count: number;
  columns: ColumnProfile[]; dataset_name?: string; dataset_version?: number;
}
export interface Dataset {
  id: string; name: string; logical_name: string; version: number; file_type: string; size_bytes: number; sha256: string;
  status: "pending" | "processing" | "ready" | "failed"; error: string | null; source_kind: string; parent_id: string | null;
  created_at: string; job_id: string | null; sheets: SheetInfo[];
}
export interface Job {
  id: string; kind: string; status: string; progress: number; message: string; attempts: number; error: string | null;
  template_id: string | null; name: string | null; created_at: string; started_at: string | null; finished_at: string | null;
  checkpoint_stages: string[]; result?: any; logs?: { t: string; msg: string; trace?: string }[]; params?: any;
}
export interface OutputFile {
  id: string; job_id: string | null; kind: string; file_name: string; format: string; size_bytes: number; row_count: number; meta: any; created_at: string;
}
export interface Template {
  id: string; name: string; description: string; version: number; config: Spec; file_name_pattern: string; output_format: string;
  status: string; created_at: string; updated_at: string; versions?: { version: number; change_note: string; created_at: string }[];
}

export type FilterOp = "eq" | "ne" | "gt" | "gte" | "lt" | "lte" | "in" | "not_in" | "contains" | "starts_with" | "ends_with" | "is_null" | "not_null" | "between";
export interface RowFilter { column: string; op: FilterOp; value?: any }
export interface Measure { column: string; fn: "sum" | "count" | "min" | "max" | "mean" | "first" | "last" | "n_unique"; alias?: string | null }
export interface Dedupe { keys: string[]; action: "flag" | "keep_first" | "keep_last" | "drop_all" }
export interface SourceSpec {
  alias: string; sheet_id: string; columns?: string[] | null; rename?: Record<string, string>; filters?: RowFilter[];
  row_range?: { start?: number | null; end?: number | null } | null; dedupe?: Dedupe | null;
  aggregate?: { group_by: string[]; measures: Measure[] } | null;
}
export interface StepSpec {
  type: "join" | "append"; source: string; left_on: string[]; right_on: string[];
  how: "inner" | "left" | "right" | "full" | "anti" | "semi"; cardinality: "1:1" | "1:m" | "m:1" | "m:m";
  on_violation: "warn" | "error"; match_mode: "exact" | "case_insensitive" | "normalized"; ignore_leading_zeros: boolean;
  add_source_column: boolean;
}
export interface OutputSpec {
  columns?: { source: string; name?: string | null }[] | null; sort: string[]; sort_descending: boolean;
  format: "xlsx" | "csv" | "parquet"; file_name_pattern: string; include_exception_sheets: boolean; include_lineage: boolean;
}
export interface Spec { base: string; sources: SourceSpec[]; steps: StepSpec[]; dedupe?: Dedupe | null; output: OutputSpec }
