# NOVARQ DataForge

Enterprise data integration, Excel consolidation, validation and reconciliation platform.
_Connect. Transform. Validate. Reconcile._

This repository is the **Phase 1** build: upload → preview → multi-file consolidation → Excel/CSV/Parquet
output, with durable background jobs, reusable templates, a dashboard and an audit log.
See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the design, schema and the phase plan.
Business users (finance, ops, lending): start with the [user guide](docs/user-guide/README.md).

## Run locally (one process serves API + UI)

Requirements: Python 3.11+, Node 20+.

```bash
# backend deps
pip install -r backend/requirements.txt
# build the UI once
cd frontend && npm install && npm run build && cd ..
# start (SQLite + ./var storage by default)
cd backend && uvicorn app.main:app --port 8000
```

Open http://localhost:8000 — API docs at http://localhost:8000/docs.

For UI development with hot reload: run the backend as above and `cd frontend && npm run dev`
(http://localhost:5173, proxies `/api`).

### With PostgreSQL / Docker

```bash
docker compose up --build        # app on :8000, Postgres 16, persistent volumes
```

Or point a local run at Postgres:
`NOVARQ_DATABASE_URL=postgresql+psycopg://novarq:novarq@localhost:5432/novarq uvicorn app.main:app`

| Variable | Default | Meaning |
|---|---|---|
| `NOVARQ_DATABASE_URL` | SQLite in `var/` | metadata database |
| `NOVARQ_DATA_DIR` | `./var` | object storage root (Parquet, uploads, outputs) |
| `NOVARQ_WORKERS` | 2 | background job threads |
| `NOVARQ_MAX_UPLOAD_MB` | 2048 | per-file upload limit |
| `NOVARQ_MAX_ZIP_MEMBERS` / `NOVARQ_MAX_ZIP_UNCOMPRESSED_MB` | 200 / 8192 | ZIP safety limits |

## Sample data

```bash
python samples/generate_samples.py            # 5 BFSI workbooks in samples/bfsi (synthetic)
python samples/generate_large.py big.csv 10000000   # 10M-row payments CSV for scale tests
```

The five workbooks reproduce real-world mess on purpose: a title row above the customer header,
a differently named and lower-cased customer key in the loan file, leading-zero loan numbers,
orphan loans and payments, and duplicate payment rows.

## Tests

```bash
cd backend && pytest -q                       # 11 tests incl. Scenario A over HTTP and job recovery
NOVARQ_TEST_DATABASE_URL=postgresql+psycopg://novarq:novarq@localhost:5432/novarq pytest -q
```

## API (summary — full OpenAPI at `/docs` and `docs/openapi.json`)

| Method & path | Purpose |
|---|---|
| `POST /api/datasets/upload` | multipart `files[]`; ZIPs expand into child datasets; returns ingest job ids |
| `GET /api/datasets`, `GET/DELETE /api/datasets/{id}`, `POST /api/datasets/{id}/reprocess` | file registry, re-ingest with header row / separator overrides |
| `GET /api/sheets`, `GET /api/sheets/{id}`, `GET /api/sheets/{id}/rows` | sheets, profiles, paged/sorted/searched rows (DuckDB) |
| `POST /api/consolidation/preview` / `columns` / `run` | preview first N base rows, list resulting columns, start a job |
| `GET/POST /api/templates`, `GET/PUT/DELETE /api/templates/{id}`, `POST …/duplicate`, `GET …/export`, `POST /api/templates/import` | template lifecycle with version history |
| `GET /api/jobs`, `GET /api/jobs/{id}`, `POST …/retry`, `POST …/cancel` | job monitoring and recovery |
| `GET /api/outputs`, `GET /api/outputs/{id}/download`, `DELETE /api/outputs/{id}` | deliverables |
| `GET /api/dashboard`, `GET /api/audit` | KPIs and audit trail |
