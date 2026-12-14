# LeadPilot AI

AI-powered sales CRM for small service businesses: web app, iOS/Android app, and a FastAPI backend with an AI copilot that works through a controlled, audited tool registry.

```
web/       Next.js 16 + React 19 + Tailwind 4      (web CRM)
mobile/    Expo SDK 58 + Expo Router + React Native  (iOS & Android)
backend/   FastAPI + SQLAlchemy 2 + Alembic + Celery (API, AI orchestrator, worker)
infra/     Postgres init script (non-superuser app role so Row-Level Security applies)
```

## Run it (Docker)

```bash
cp .env.example .env          # optional: set JWT_SECRET, ANTHROPIC_API_KEY
docker compose up --build
```

| What | URL |
|---|---|
| Web app | http://localhost:3000 |
| API docs (OpenAPI) | http://localhost:8000/api/docs |
| Health | http://localhost:8000/api/health |

Demo data is loaded on first start (`SEED_DEMO=true`). Sign in with any of these, password `demo1234`:

| Email | Role |
|---|---|
| owner@demo.leadpilot.app | Owner |
| manager@demo.leadpilot.app | Sales Manager |
| rep@demo.leadpilot.app | Sales Rep (sees only their assigned leads) |

Or click **Create a workspace** to register a fresh tenant.

### AI provider

The copilot runs on the Claude API (`claude-opus-5-5` by default) when `ANTHROPIC_API_KEY` is set on the **server** (`.env`). The key is never sent to the web or mobile apps.

Without a key, the copilot runs in **offline demo mode**: a deterministic, rule-based planner that answers the example questions from the blueprint. It goes through exactly the same tool registry, permission gateway, approval flow and audit log, so you can test the whole governance path without an AI bill. The UI shows "Demo mode" when this is active.

## Host it online (demo)

One small Ubuntu server and one command: see [deploy/README.md](deploy/README.md) for the step-by-step AWS Lightsail guide (HTTPS included, no domain needed).

## Run the mobile app

```bash
cd mobile
npm install
EXPO_PUBLIC_API_URL=http://<your-computer-LAN-IP>:8000 npx expo start
```

Scan the QR code with Expo Go (Android) or the Camera app (iOS). On a phone, `localhost` is the phone itself, so use your computer's LAN IP. Add `http://<LAN-IP>:8081` to `CORS_ORIGINS` only if you also use the Expo web target. For store builds use EAS (`npx eas-cli@latest build`).

Tabs: **Home** (KPIs, follow-ups, quick lead), **Leads** (search, filters, FAB to add), **Pipeline** (stage switcher, tap to move), **Tasks** (today/overdue/upcoming, tap to complete), **AI** (copilot chat with approve/reject). Lead screen has click-to-call, WhatsApp and email buttons, notes, timeline and AI summary.

## Run without Docker (development)

```bash
# Postgres 16 + Redis running locally; create a NON-superuser role that owns the DB:
#   CREATE ROLE leadpilot LOGIN PASSWORD 'leadpilot'; CREATE DATABASE leadpilot OWNER leadpilot;
python -m venv .venv && . .venv/bin/activate
pip install -r backend/requirements-dev.txt
cd backend
alembic upgrade head && python -m app.seed
uvicorn app.main:app --reload                       # API on :8000
celery -A app.worker worker --beat --loglevel=info  # reminders + approval expiry

cd ../web && npm install && npm run dev             # web on :3000
```

## Tests

```bash
cd backend
createdb -O leadpilot leadpilot_test   # once
pytest -q                              # 30 tests
```

Covers registration/login, refresh-token rotation with reuse detection, logout and password reset, RBAC (reps vs managers vs admins vs owner), lead CRUD/scoring/duplicates/CSV import, pipeline stage changes, activities, dashboard numbers matching the database, the AI approval flow (nothing written before approval, audit entries after), tool-argument validation, agent tool allow-lists, the append-only audit log, and **cross-tenant isolation** at both the API and the Postgres RLS layer.

Web: `cd web && npm run typecheck && npm run build`. Mobile: `cd mobile && npx tsc --noEmit`.

## Architecture

Modular monolith, one REST API (`/api/v1`) for web and mobile.

- **Tenancy.** Every CRM row has `tenant_id`. The client sends `X-Workspace-Id`; the server only accepts it after checking the user's active membership, then sets `app.tenant_id` on the DB connection. Queries filter by tenant in code **and** Postgres Row-Level Security (`FORCE ROW LEVEL SECURITY`) blocks any row from another tenant, even if a filter is forgotten. The app role is not a superuser, so RLS applies to it.
- **Auth.** Argon2id passwords, 15-minute JWT access tokens, opaque refresh tokens stored hashed and rotated on every use; reusing an old refresh token revokes the whole session family. Logout, logout-all, password reset (revokes sessions). Login/register/reset are rate limited (Redis, in-memory fallback).
- **RBAC.** Owner > Admin > Sales Manager > Sales Rep. Reps see and manage leads assigned to or created by them; managers and above see the team pipeline; admins manage members; only owners grant admin/owner and the last owner can't be demoted.
- **AI copilot** (`backend/app/ai/`):
  - `tools.py` is the **tool registry**: `get_leads`, `summarise_lead`, `get_pipeline`, `get_activities` (read) and `create_followup_task`, `update_lead_priority`, `create_email_draft`, `create_quote_draft` (write). Each has a strict Pydantic schema (`extra="forbid"`), so the model can't pass a tenant id or invent fields.
  - The **permission gateway** checks the agent's allow-list and the user's role, validates arguments, and runs reads through the same tenant-scoped service code as the REST API.
  - **Write tools never execute directly.** They create an `ai_action_approvals` row with a human-readable preview. Approving re-validates the stored arguments and executes them with the approver's permissions; every proposal, approval, rejection and execution is written to `audit_logs`, which a database trigger makes append-only. Follow-up tasks can be pre-authorised per request (still audited).
  - Four agents (Lead Assistant, Follow-up Assistant, Sales Analyst, Proposal Assistant) are the same loop with different tool allow-lists. Sales Analyst is read-only.
  - Customer-written text is labelled `_untrusted` in tool results and the system prompt tells the model to treat it as data. Drafts are never sent; no tool can send external messages or run SQL.
  - Token usage and estimated cost are recorded per request in `ai_usage`.
- **Worker.** Celery + Redis beat: marks reminders for activities due within 30 minutes (audited) and expires stale approvals.

## Not in this MVP yet

Deliberately left for the next phase, per the blueprint's roadmap:

- Email delivery (invites and password reset return a dev token outside production), push notifications for reminders, WhatsApp/email/calendar integrations.
- Attachments on S3-compatible storage, custom fields, configurable pipeline stages.
- MFA, managed OIDC, moving the web refresh token to an httpOnly cookie.
- Playwright and mobile end-to-end suites, an AI evaluation dataset.
- Billing, usage limits, staging/production deploy config.
- The mobile app uses React Native `StyleSheet` with a shared theme rather than NativeWind.
