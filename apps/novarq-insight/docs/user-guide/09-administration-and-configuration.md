# 9. Administration and Configuration Manual

[← Guide index](README.md)

For **Owners**, **Admins** and **IT administrators**. In-app screens are covered in [3.17 Administration](03-screen-by-screen-manual.md#317-administration) and [3.18 Settings](03-screen-by-screen-manual.md#318-settings). This manual adds deployment, security, backup and the status of each configuration area.

## 9.1 Configuration areas at a glance

| Area | Where | Status |
|---|---|---|
| Organisation setup | Create an organisation (registration) | ✅ |
| Company profile | Settings → Name | ✅ (name only; no address, logo or tax IDs) |
| Financial year | Settings → Financial year starts in | ✅ |
| Currency | Settings → Currency | ✅ (formatting only) |
| Time zone | Settings → Time zone | 🟡 Stored, not yet used |
| Data retention | Settings → Data retention (days) | 🟡 Stored, **not enforced** |
| Department creation | – | 🔵 Not available. Departments are a fixed list of dashboard labels (General, CEO, Finance, Sales, Operations, HR, Marketing, Procurement, Inventory). |
| Branch and location setup | – | 🔵 Not available. Keep branch or location as a column in your data, and filter or cross-filter on it. |
| User creation | Administration → Add user | ✅ |
| Role assignment | Administration → Users → Role | ✅ |
| Permissions | Fixed per role (Administration → Roles & permissions) | ✅ view only; 🔵 custom roles in Phase 3 |
| Workflow configuration | – | 🔵 Not available |
| Notification settings | – | 🔵 Not available (no notifications today) |
| API configuration | Environment variables; OpenAPI at `/docs` | ✅ for IT |
| Integration setup | Integration Marketplace | 🟡 Catalogue only; file upload is the only working integration |
| Security settings | Environment variables plus role management | ✅ |
| Backup and recovery | Database and storage volume (IT) | ✅ by infrastructure procedure (below) |
| Audit logs | Administration → Audit log | ✅ |

## 9.2 Deployment and installation

### Docker (recommended)

Prerequisites: Docker with the Compose plugin, 2 vCPU and 4 GB RAM as a starting point, and disk space for uploaded files and versions.

```bash
git clone <your copy of the repository> novarq-insight && cd novarq-insight
cp .env.example .env
# edit .env:
#   NOVARQ_SECRET_KEY=<long random string, e.g. output of: openssl rand -hex 32>
#   POSTGRES_PASSWORD=<strong password>
#   NOVARQ_SEED_DEMO=false        # for a real organisation
docker compose up -d --build
```

The application is served at `http://<server>:8080`. Put it behind your HTTPS reverse proxy (for example Nginx, Traefik or a cloud load balancer) for production.

What the container does at start-up:

1. Applies database migrations (`alembic upgrade head`).
2. If `NOVARQ_SEED_DEMO=true`, creates the demo organisation (`demo@example.com` / `Demo@12345`) with sample data. **Set it to `false` in production**, or remove the demo organisation's access.
3. Starts the API and web application on port 8000 inside the container (mapped to 8080).

There is a health check at `GET /api/health`.

### Without Docker

See the repository [README](../../README.md#local-development): Python 3.12+, Node 20+, `alembic upgrade head`, `uvicorn app.main:app`, and `npm run build` (serve the built files from `backend/static`, or run `npm run dev` for development).

## 9.3 Environment settings

All settings are environment variables starting with `NOVARQ_`.

| Variable | Default | Purpose | Recommendation |
|---|---|---|---|
| `NOVARQ_DATABASE_URL` | SQLite file | Metadata database | `postgresql+psycopg://user:pass@host:5432/novarq` in production |
| `NOVARQ_SECRET_KEY` | dev value | Signs sessions and encrypts connector secrets | **Mandatory.** Long and random. Changing it signs everyone out. |
| `NOVARQ_STORAGE_DIR` | `backend/storage` (`/data/storage` in Docker) | Uploaded files and Parquet version snapshots | Persistent volume, included in backups |
| `NOVARQ_MAX_UPLOAD_MB` | `50` | Maximum upload size | Raise for large extracts, within your proxy's limit |
| `NOVARQ_ACCESS_TOKEN_MINUTES` | `720` (12 h) | Session length | Shorten (for example 480) for stricter environments |
| `NOVARQ_RATE_LIMIT_PER_MINUTE` | `600` | Requests per minute per client IP | Raise if many users share one office IP |
| `NOVARQ_CORS_ORIGINS` | localhost ports | Allowed browser origins | Set to your public URL |
| `NOVARQ_SEED_DEMO` | `false` (`true` in `.env.example`) | Seed the demo organisation | `false` in production |
| `NOVARQ_ENVIRONMENT` | `development` | Environment label | `production` |

## 9.4 Organisation setup and company profile

1. The first user registers the organisation ([3.2](03-screen-by-screen-manual.md#32-create-your-organisation)) and becomes the Owner.
2. **Settings → Organisation**: set the **Name**, **Financial year starts in** (April for Indian FY; January for calendar-year companies) and **Currency** (INR, USD, EUR, GBP, AED or SGD). Click **Save organisation settings**.
3. Changing the financial-year month changes FY labels and presets for every dashboard. Do it before go-live.

> Each NOVARQ installation can host many organisations. Each one is completely isolated: users, datasets, dashboards and audit logs are visible only inside their own organisation. One email address can belong to only one organisation.

## 9.5 Departments, branches and locations

There are no department or branch master records today. The recommended practice:

| Need | How to model it today |
|---|---|
| Group dashboards by department | Set the **Department** label on each dashboard; filter the Dashboards list by department. |
| Analyse by branch, region or location | Keep `Branch`, `Region` and `Location` columns in every dataset. Use them as dimensions, widget filters and cross-filters. |
| Restrict a branch to its own data | 🔵 Not possible technically until row-level security (Phase 3). Interim: separate datasets and dashboards per branch, enforced by policy. |
| Branch targets | Upload a targets sheet (for example the *Branch targets* sheet in the training workbook) as its own dataset, and show it next to actuals. Joins are Phase 2. |

## 9.6 Users, roles and permissions

* **Create:** Administration → **Add user** (Owner and Admin only). The default role is Viewer.
* **Assign or change a role:** the **Role** dropdown in the Users table. Only Owners can create or change Owners. The last active Owner cannot be demoted.
* **Deactivate or reactivate:** click the **Active / Deactivated** badge. Deactivation revokes all sessions immediately.
* **Delete:** not available. Deactivate instead; the audit trail is preserved.
* **Reset a password:** there is no admin reset or "forgot password" in the UI today (🔵). Workaround: the user changes their own password in Settings. If a user is locked out, IT can reset the password hash through the API or database, or the Admin creates a new account with a different email and deactivates the old one.
* **Sign out everywhere:** happens automatically when a password is changed or a user is deactivated. An API endpoint (`POST /api/auth/logout-all`) also exists for IT.
* The full permission matrix is in [4.2](04-role-based-manuals.md#42-permission-matrix).

## 9.7 Security settings and controls

| Control | Implementation |
|---|---|
| Password storage | Bcrypt hash; minimum 8 characters |
| Sessions | Signed JWT, 12 hours by default; invalidated on password change or deactivation |
| Authorisation | Permission checked on every API call; buttons hidden in the UI |
| Tenant isolation | Every record carries the organisation ID; every query filters by the caller's organisation |
| Query safety | Dashboards send structured query specs only. Column names are validated and quoted, values are parameterised, and calculated-field formulas use an allow-list of functions |
| Secrets | Connector credentials (for future connectors) are encrypted with a key derived from `NOVARQ_SECRET_KEY` |
| Rate limiting | Per-IP sliding window (default 600 per minute) returns "Too many requests, slow down" |
| Container | Runs as a non-root user |
| Audit | Sign-ins, uploads, imports, restores, exports, deletions, dashboard saves, user and settings changes, with user, IP and time |

**Hardening checklist:** HTTPS at the proxy · strong `NOVARQ_SECRET_KEY` and database password · `NOVARQ_SEED_DEMO=false` · CORS set to your domain · at least two Owners · monthly access review · OS and container image patching.

## 9.8 API configuration

* Interactive API documentation (OpenAPI/Swagger) is at `/docs` on the server.
* Authentication: `POST /api/auth/login` returns a bearer token. Send it as `Authorization: Bearer <token>`.
* The API reference is in [`docs/API.md`](../API.md).
* There are no API keys or service accounts for third parties today (🔵). Integrations would use a normal user account with the least role needed.

## 9.9 Integration setup

Only **Excel / CSV upload** is available. All other connectors in the Integration Marketplace are catalogue entries marked with their planned phase ([3.16](03-screen-by-screen-manual.md#316-integration-marketplace)). Plan integrations as **scheduled exports from the source system plus an upload by an Editor** until Phase 2 connectors ship.

## 9.10 Backup and recovery

NOVARQ's state lives in two places. **Both** must be backed up together.

| Component | Contains | Docker location |
|---|---|---|
| PostgreSQL database | Organisations, users, roles, datasets metadata, versions metadata, dashboards, audit log | Volume `pgdata` |
| Storage directory | Uploaded original files and one Parquet snapshot per dataset version | Volume `storage` (`/data/storage`) |

**Daily backup example**

```bash
# database
docker compose exec -T db pg_dump -U novarq -Fc novarq > backup/novarq-$(date +%F).dump
# storage
docker run --rm -v novarq-insight_storage:/data -v "$PWD/backup":/backup alpine \
  tar czf /backup/storage-$(date +%F).tgz -C /data .
```

(The volume name prefix depends on your Compose project name. Check it with `docker volume ls`.)

**Restore**

1. Stop the app: `docker compose stop app`.
2. Restore the database: `docker compose exec -T db pg_restore -U novarq -d novarq --clean < backup/novarq-YYYY-MM-DD.dump`.
3. Restore storage: extract the matching `storage-YYYY-MM-DD.tgz` into the storage volume.
4. Start the app: `docker compose start app`.

Always restore a database and storage pair **from the same backup time**.

**Business-level recovery** (no IT needed): a bad import is reversed with **Restore** in Version history ([3.12](03-screen-by-screen-manual.md#312-dataset-detail)). A deleted dataset or dashboard **cannot** be recovered in the app. It needs an infrastructure restore.

**Retention:** the **Data retention (days)** setting is not enforced. Every version is kept until the dataset is deleted, so plan storage growth accordingly (about the compressed size of each upload per version).

## 9.11 Audit logs

* **Where:** Administration → **Audit log** (Owner, Admin). It shows the latest 200 events. The API can filter by entity type.
* **Recorded actions:** `org.created`, `org.updated`, `user.login`, `user.created`, `user.updated`, `user.password_changed`, `upload.staged`, `dataset.create`, `dataset.merge`, `dataset.append`, `dataset.replace`, `dataset.updated`, `dataset.restored`, `dataset.exported`, `dataset.deleted`, `calculated_field.created`, `dashboard.created`, `dashboard.generated`, `dashboard.saved`, `dashboard.duplicated`, `dashboard.deleted`, `dashboard.exported`.
* **Each entry:** action, user email, details (for example file name, version, format or changed fields), IP address (in the API), and time.
* **Review cadence:** weekly for deletions and role changes; monthly for full review. Keep database backups for as long as your audit policy requires, because the audit log has no export button today (🔵).

## 9.12 Administrator routine

| Frequency | Task |
|---|---|
| Daily | Overview: Data processing failures; Latest synchronisation within service level |
| Weekly | Audit log: deletions, role changes, unusual exports. Users: deactivate leavers |
| Monthly | Access review by role; datasets with quality below 90%; storage growth; backup restore test (quarterly at minimum) |
| On every release | Back up, deploy, smoke test (sign in, open a dashboard, upload a small file, export a PDF) |
