# Architecture

## Components

| Layer | Technology | Responsibility |
|---|---|---|
| Web app | React 19, TypeScript, Tailwind 4, Vite, TanStack Query, react-grid-layout 2, ECharts 6 | UI, dashboard builder, chart rendering, client-side PDF snapshot |
| API | FastAPI, Pydantic 2 | REST endpoints, auth, RBAC, validation, OpenAPI docs at `/docs` |
| Metadata DB | PostgreSQL (SQLite for local dev), SQLAlchemy 2, Alembic | Organisations, users, datasets, versions, dashboards, audit |
| Ingest engine | pandas, openpyxl, xlrd | Format detection, header detection, type inference, quality profiling, diffing |
| Analytical store | Parquet (one immutable file per dataset version) | Historical snapshots, cheap columnar reads |
| Query engine | DuckDB | Aggregations, time grains, filters and calculated measures over Parquet |
| Reporting | ReportLab, openpyxl, html-to-image + jsPDF | PDF and Excel exports |

## Request flow: upload → version → dashboard

1. `POST /api/uploads` stores the raw file and parses every sheet. It returns the detected columns, types, preview, quality report, suggested primary key and **matches** against existing datasets (column-name overlap plus filename similarity).
2. `POST /api/uploads/{id}/commit` with `mode` = `create | append | merge | replace`:
   * The incoming sheet is renamed and coerced onto the target schema using the column mapping. Columns not in the dataset become new columns.
   * `versioning.compute_new_snapshot` dedupes the file, then compares it with the previous snapshot. The comparison uses the primary key, or a full-row hash when there is no key.
   * A new Parquet snapshot `vNNNNN.parquet` is written. The writer refuses to overwrite an existing version. A copy of the source file is kept next to it.
   * `DatasetVersion` (with the change summary), `DataQualityResult`, `DataRefreshJob` and `AuditLog` rows are recorded.
3. Dashboards always query the dataset's current version, so they update as soon as a commit succeeds.
4. `POST /api/widget-data` turns a widget config and the runtime filters (date range, cross-filters) into a `QuerySpec`. It compiles the spec to parameterised DuckDB SQL and runs it.

## Data model (core entities)

All tenant tables carry `org_id` (indexed FK → `organizations`, `ON DELETE CASCADE`).

* **organizations**: name, slug, fiscal-year start month (default 4 = April), currency, timezone, data region, retention
* **permissions**, **roles** (per org, JSON permission list), **users** (`token_version` revokes sessions)
* **workspaces**
* **connectors** (catalog/marketplace), **data_sources** (`encrypted_credentials`), **api_connections**
* **uploads** (staged files)
* **datasets** → **dataset_versions** (immutable, `change_summary`, `schema`) → **data_quality_results**
* **dataset_columns** (data type, business/semantic type, PK flag, profile stats)
* **data_refresh_jobs** (sync log: trigger, status, attempts, log)
* **data_models**, **relationships**, **calculated_fields**
* **dashboards** (pages, settings) → **dashboard_widgets** (type, config JSON, layout x/y/w/h), **dashboard_filters**
* **reports**, **scheduled_reports**
* **audit_logs** (indexed by `org_id, created_at`)
* **ai_conversations**

The migration is `backend/alembic/versions/0001_initial_schema.py`. It has been run on PostgreSQL 16 and SQLite.

## Security

* Passwords are hashed with bcrypt. JWTs use HS256 and carry `org` and `tv` (token version) claims. Every request re-checks the user's org, active flag and token version.
* Permissions are enforced on every endpoint with `require("<permission>")`. Viewers cannot upload or edit.
* Tenant isolation: every lookup checks `org_id`. Tests confirm that another org gets a 404 for any foreign dataset or dashboard.
* Query safety: identifiers are checked against the schema, values are bound as parameters, and formulas use a whitelisted tokenizer. Tests cover injection attempts.
* Credentials for future connectors are Fernet-encrypted with a key derived from `NOVARQ_SECRET_KEY`.
* An in-process rate limiter applies per IP. Swap it for Redis when running several replicas.
* Use TLS in transit (terminate at your proxy or load balancer) and encrypted volumes or disks at rest.

## Scaling path

* Move `NOVARQ_STORAGE_DIR` to S3-compatible object storage. DuckDB reads Parquet from S3 natively.
* Run uploads and commits in a background worker (RQ or Celery with Redis) for very large files. The `data_refresh_jobs` table already models queued, running, succeeded and failed states and attempts.
* Add ClickHouse when datasets outgrow single-node DuckDB. The `QuerySpec` abstraction keeps the frontend unchanged.
