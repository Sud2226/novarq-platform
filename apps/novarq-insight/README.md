# NOVARQ INSIGHT

**Connect Data. Discover Intelligence. Drive Decisions.**

NOVARQ INSIGHT is a multi-tenant business intelligence platform. Business users upload Excel or CSV files, track every change across dataset versions, and build interactive dashboards with drag and drop. No code is needed.

![Dashboard](docs/screenshot-dashboard.png)

This repository holds **Phase 1, the functional MVP**. Everything listed below runs end to end with real parsing, real persistence and real queries. Nothing is mocked.

## What works today (Phase 1)

| Area | Capabilities |
|---|---|
| **Auth & organisations** | Register an organisation, sign in with JWT, revoke all sessions, change password. Roles: Owner, Admin, Editor, Viewer (permission based). Each organisation's data is kept separate. Audit trail of every action. |
| **Upload engine** | Upload `.xlsx`, `.xls`, `.csv` and `.tsv` files, including several at once. The engine detects the file format, every worksheet and the header row (it skips title rows), and works out data types: date, currency, numeric, categorical, identifier, boolean and text. It understands ₹/$/€ amounts, `1,23,456.00` style numbers, `(negative)` values, percentages and Indian `dd/mm/yyyy` dates. It shows a preview and a data-quality score, and flags missing values, invalid values, duplicate rows and duplicate keys. |
| **Incremental updates** | Recognises when a new file updates an existing dataset (by matching columns). You can map file columns to dataset columns, and **create**, **append**, **merge (upsert by primary key)** or **replace**. Each import reports new, updated, unchanged, duplicate, removed (or kept but missing from the file) and failed-validation records, with samples of the before and after values. **Every import writes a new immutable version**, so history is never overwritten. You can compare any two versions or restore an old one (the restore becomes a new version). Each import is logged as a sync job. |
| **Dashboard builder** | Drag widgets in from the component library, then move and resize them, duplicate or delete them, and undo or redo (Ctrl+Z / Ctrl+Y). Dashboards can have several pages. There is a Preview mode, save and reload, and a warning when you leave with unsaved changes. Layouts adapt to desktop, tablet and mobile (stacked). There is also a one-click **auto-generated dashboard** for any dataset. |
| **Visuals** | KPI card (with change vs the previous period or the same period last year), gauge, progress bar, column, bar, stacked column, line, area, stacked area, pie, donut, waterfall, funnel, scatter, heatmap, pivot table, data grid, text and image. That is 13 chart types plus KPI, table and content widgets. Colour palettes and a custom primary colour, data labels and legends. |
| **Analysis** | Dimensions and measures (sum, average, count, distinct count, min, max, median). Time grains: hour, day, week, month, quarter, year, **financial quarter and financial year** (April–March by default, configurable). **Calculated fields** such as `SUM([Revenue]) - SUM([Cost])`. Filters per widget. |
| **Interactivity** | Dashboard-wide date filter with presets (this or last FY, FY to date, last 30 days and more, or a custom range). Ranges can count back from the latest date in the data. Click a chart to **cross-filter** the whole dashboard. Click a time bucket to **drill down** into that period. "View underlying data" shows **drill-through** to the raw records. |
| **Exports** | Dashboard as a **visual PDF snapshot**, a server-rendered **PDF report** (KPIs, charts and tables) or an **Excel workbook** (one sheet per widget). Datasets, and any version of a dataset, as CSV or Excel. |
| **Navigation** | Overview, Dashboards, Reports, Data Sources, Data Workspace, Data Modelling, AI Insights, Automation, Integration Marketplace, Administration and Settings. Sections that belong to later phases say so and show what already exists. |

## Quick start (Docker)

```bash
cp .env.example .env          # set NOVARQ_SECRET_KEY to a long random string
docker compose up --build
```

Open http://localhost:8080 and sign in as **demo@example.com / Demo@12345**. The demo organisation is seeded with the sample datasets (including a merged April 2025 update) and a Sales dashboard. Set `NOVARQ_SEED_DEMO=false` to skip the seed.

## Local development

Requirements: Python 3.12+ and Node 20+.

```bash
# backend (SQLite by default; set NOVARQ_DATABASE_URL for PostgreSQL)
python -m venv .venv && . .venv/bin/activate
pip install -r backend/requirements-dev.txt
cd backend
alembic upgrade head
python -m app.seed                 # optional demo org + data
uvicorn app.main:app --reload      # http://localhost:8000, API docs at /docs

# frontend (in a second terminal)
cd frontend
npm install
npm run dev                        # http://localhost:5173 (proxies /api to :8000)
```

To regenerate the sample files, run `python scripts/generate_sample_data.py`. The files are:

* `Sales.xlsx` holds 3,556 orders from FY2023-24 and FY2024-25.
* `Sales_update_Apr2025.xlsx` holds new April orders, 25 corrected orders, 60 unchanged orders and 5 duplicates.
* `Customers.csv` uses ₹ amounts, `dd/mm/yyyy` dates and has a few blanks.
* `Products.xlsx` is the product list.

## Tests

```bash
cd backend && pytest -q                         # 22 tests: parsing, versioning, query engine, API flows, RBAC, tenant isolation
NOVARQ_DATABASE_URL=postgresql+psycopg://user:pass@localhost/novarq_test pytest -q
cd frontend && npm run build                    # type-check + production build
```

CI (`.github/workflows/ci.yml`) runs migrations and tests on PostgreSQL and SQLite, builds the frontend and builds the Docker image.

## Architecture (lean by design)

```
React + TypeScript + Tailwind (Vite)        FastAPI (REST, OpenAPI at /docs)
  react-grid-layout · ECharts · TanStack Query    ├─ SQLAlchemy 2 + Alembic → PostgreSQL (metadata)
                                                  ├─ pandas ingest engine (type inference, quality, diffing)
                                                  ├─ immutable Parquet snapshot per dataset version
                                                  └─ DuckDB query engine over Parquet (safe, parameterised)
```

* **One container** serves the API and the built web app. PostgreSQL is the only other service.
* Parquet snapshots work as the analytical store, and DuckDB is the engine. This keeps the MVP light (no ClickHouse, Redis or Kafka yet). `storage_dir` can move to S3-compatible storage when scale requires it.
* The query layer accepts **JSON query specs, never raw SQL**. Column names are checked against the dataset schema and quoted. Values are bound as parameters. Calculated fields use a whitelisted formula language. The Phase 3 AI copilot will build on this layer.
* Every tenant table has an indexed `org_id` foreign key, and every query is filtered by the caller's organisation.
* Connector credentials are Fernet-encrypted (`security.encrypt_secret`) and never stored in plaintext. The schema for this is ready for Phase 2 connectors.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the data model and roadmap, and [docs/API.md](docs/API.md) for the API reference.

The **business user guide** is in [docs/user-guide/](docs/user-guide/README.md). It has 12 documents, from an executive overview to a screen-by-screen manual, role guides, training plan and quick reference, illustrated with real screenshots.

## Configuration

All settings are environment variables prefixed with `NOVARQ_`:

| Variable | Default | Notes |
|---|---|---|
| `NOVARQ_DATABASE_URL` | `sqlite:///backend/novarq.db` | Use `postgresql+psycopg://…` in production |
| `NOVARQ_SECRET_KEY` | dev value | **Must** be set in production. Used to sign JWTs and to encrypt credentials |
| `NOVARQ_STORAGE_DIR` | `backend/storage` | Uploaded files and Parquet versions |
| `NOVARQ_MAX_UPLOAD_MB` | `50` | |
| `NOVARQ_ACCESS_TOKEN_MINUTES` | `720` | |
| `NOVARQ_RATE_LIMIT_PER_MINUTE` | `600` | Per client IP |
| `NOVARQ_CORS_ORIGINS` | localhost dev ports | Comma-separated |

## Roadmap

* **Phase 2:** PostgreSQL, MySQL, Google Sheets and REST connectors; scheduled sync with retries and failure alerts; a visual join and relationship builder for a unified model; WebSocket push refresh.
* **Phase 3:** AI copilot (natural language to validated query spec, with the supporting calculation and source rows shown); forecasting; anomaly detection; dataset, row-level and column-level security; scheduled email reports; PowerPoint export.
* **Phase 4:** ERP and CRM connectors (SAP, Dynamics, Tally, Salesforce, HubSpot, Zoho…), marketplace configuration flows, embedded analytics, white-label, private deployment and Kubernetes.
