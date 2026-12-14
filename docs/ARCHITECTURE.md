# NOVARQ DataForge — System Architecture

_Connect. Transform. Validate. Reconcile._

## 1. Shape of the system

```
 Browser (React + TS + Tailwind, AG Grid, React Flow)
   │  REST/JSON (only pages of data ever cross the wire)
   ▼
 FastAPI app ─────────────── metadata ──────────────► PostgreSQL (SQLite for local dev)
   │  routers: datasets · consolidation/templates · jobs · outputs · dashboard · audit
   │
   ├─ Job runner (durable queue in `jobs` table, thread pool; Celery/RQ drop-in)
   │     ingest  → engine/ingest.py   (format detection, sheet discovery, Parquet)
   │     consolidate → engine/consolidate.py (Polars lazy plan) → engine/export.py
   │
   └─ Object storage (local FS now; S3/MinIO behind the same interface)
         {tenant}/datasets/{id}/source/<original file>
         {tenant}/datasets/{id}/sheets/sheet_N.parquet      ← columnar staging
         {tenant}/jobs/{id}/master.parquet, exc_*.parquet   ← committed stages
         {tenant}/jobs/{id}/out/<rendered file name>        ← deliverables
```

**Principle:** bulk data never lives in the relational DB or the browser. Every worksheet is
materialised once as Parquet (with a `__source_row` column = row number in the original file), and
every downstream step is a lazy Polars/DuckDB query over those files. Postgres holds metadata,
configuration, job state, exceptions and audit.

## 2. Processing engines

| Engine | File | What it does |
|---|---|---|
| Ingestion | `backend/app/engine/ingest.py` | Excel (xlsx/xlsm/xls/xlsb/ods via calamine), CSV/TSV/TXT (streamed, delimiter + encoding sniffing), JSON/NDJSON (flattened), XML (record element auto-detected), ZIP (zip-slip/bomb guarded). Detects report-style header rows, cleans and de-duplicates column names, keeps originals. |
| Typing & profiling | `backend/app/engine/profiling.py` | Promotes text to int/decimal/date/boolean only when **every** value fits; 10+ digit numbers and leading-zero values stay text (accounts, mobiles, IDs). Narrows Excel floats/datetimes when lossless. Detects PAN, IFSC, GSTIN, email, mobile, masked Aadhaar, plus currency/percentage/account/reference hints. |
| Consolidation | `backend/app/engine/consolidate.py` + `spec.py` | Declarative spec: sources (column pick, rename, filters, row range, dedupe, aggregate) → ordered join/append steps → master dedupe → output layout. Joins support inner/left/right/full/anti/semi, composite keys, exact / case-insensitive / normalized matching, leading-zero-insensitive keys, declared cardinality (1:1, 1:m, m:1, m:m) with warn/stop on violation. Every join reports matched/unmatched/duplicate-key counts and emits unmatched and duplicate rows as exception sets. |
| Export | `backend/app/engine/export.py` | Streams Parquet into XLSX with xlsxwriter constant-memory mode; rolls to Master_2, Master_3… past 1,048,575 rows; exception sets that exceed a sheet become separate CSV files. CSV/Parquet have no row limit. File-name patterns with YYYYMMDD/HHMM/HHMMSS/{TEMPLATE} tokens (IST). Never truncates. |
| Jobs | `backend/app/core/jobs.py` | Durable jobs with progress, logs, attempts, automatic retry of transient I/O errors, cancel, manual retry. Stages commit atomically (temp file + rename) and are recorded in `job.checkpoint`; a retried job resumes after the last committed stage, and outputs are registered once (no duplicates). Jobs left `running` by a crash are re-queued on boot. |

## 3. Database schema (all tables created today)

| Table | Purpose | Phase used |
|---|---|---|
| `tenants`, `users` | multi-tenancy, RBAC roles (admin/designer/analyst/approver/viewer) | 7 |
| `datasets` | one row per file (ZIP members are children); logical name + version for incoming-file detection; sha256 | 1 |
| `sheets` | worksheet → Parquet path, header row, row/column counts, column profile JSON | 1 |
| `templates`, `template_versions` | master templates with full config JSON, naming, format, approval status; immutable version history | 1–2 |
| `column_definitions` | the 19 per-column parameters (type, format, mandatory, min/max, default, null/dup handling, formula, formatting, conditional rules) | 2–3 |
| `validation_rules`, `reconciliation_rules` | structural / data / business / cross-file rules; match keys, modes, tolerances | 4 |
| `jobs` | durable queue, progress, checkpoint, logs, result stats | 1 |
| `outputs` | generated files (master, exception reports, change reports) | 1 |
| `exceptions` | row-level exceptions with every field the spec lists (file, sheet, row, key, column, expected, actual, type, severity, rule, suggestion, resolution, assignee) | 4–5 |
| `connections`, `schedules` | external sources with encrypted secrets; cron ingestion | 6 |
| `master_snapshots` | versioned masters for new/modified/deleted detection and upserts | 2/6 |
| `audit_logs` | append-only activity log | 1 |

SQLAlchemy models: `backend/app/core/models.py`. Tested on SQLite and PostgreSQL 16.

## 4. Scale design (Section 9 of the spec)

* Streaming CSV ingest (Polars `scan_csv` → `sink_parquet`), columnar Parquet staging, lazy query
  plans with predicate/projection pushdown, DuckDB for paged/sorted/searched grid reads.
* The browser grid uses AG Grid's infinite row model: 200-row blocks fetched on scroll.
* **Measured on this build (4 vCPU / 15 GB container):** a 10,000,000-row, 512 MB CSV ingested with
  type inference and profiling in ~10 s; a 10M-row left join to the loan book with unmatched-set
  extraction and two CSV outputs (~1.1 GB) in ~6 s end to end; peak server memory ~1 GB. Excel
  output writes ~27k rows/s (1.2M rows → two sheets in 44 s).
* Not yet built: partitioned datasets, Spark/distributed mode, multi-node workers, incremental
  (delta) processing. These are Phase 6.

## 5. Security posture today

Uploaded files are parsed as data only: no macros, formulas or scripts are executed (calamine reads
cached cell values; XML parsing does not resolve external entities; ZIPs are checked for path escape,
compression bombs and member counts). Storage keys are tenant-scoped and path-checked. **There is no
login yet**: Phase 1 runs as a single local admin in tenant `default`; `core/context.py` is the seam
where Phase 7 adds OIDC/JWT, RBAC and tenant isolation. Do not expose this build to a network you
don't trust.

## 6. Phase plan and status

| Phase | Scope | Status |
|---|---|---|
| 1 | Upload, preview, multi-file consolidation, export, jobs, templates (save/duplicate/version/import/export), dashboard, audit | **Built and tested** |
| 2 | Column definitions (19 parameters), drag-and-drop master designer, structure detection + mapping suggestions from templates, approval before changed mappings, new-version diff (Scenario B, I) | Next |
| 3 | Formula builder compiled to Polars expressions (no eval), derived columns, formula templates (Scenario D) | Planned |
| 4 | Validation engine + reconciliation with tolerances (Scenario C, F) | Planned |
| 5 | Exception store, assign/resolve, 11 report types (Scenario G) | Planned |
| 6 | Connectors (DBs, Gmail/Outlook, SFTP, REST, SAP, Salesforce, cloud), scheduler, PDF tables, partitioning (Scenario H at full breadth) | Planned |
| 7 | Auth, RBAC, multi-tenant isolation, encryption at rest, retention, approvals, production deployment | Planned |
