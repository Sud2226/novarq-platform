# NOVARQ Platform

One domain, one login, five independent applications on one server.

| App | Path | Source |
|---|---|---|
| LeadPilot AI | `/leadpilot/` | `apps/leadpilot-ai` |
| NOVARQ Insight | `/insight/` | `apps/novarq-insight` |
| NOVARQ DataForge | `/dataforge/` | `apps/novarq-dataforge` |
| NOVARQ AI Workforce | `/workforce/` | `apps/novarq-ai-workforce` |
| Time Machine India | `/timemachine/` | `apps/time-machine-india` |
| Agent Lab (POC) | `/agents/` | `apps/agent-lab` (four agents from awesome-llm-apps; see its README) |

The launcher, sign-in, account and admin pages live at `/`, served by `apps/platform-shell` (coming in Phase 4).

## How it fits together

```
Browser ─▶ Caddy (80/443, HTTPS) ──┬─ /auth/*        identity service (sessions, users, roles, access)
                                   ├─ /<app>/*       the app's own containers, after the gateway check
                                   └─ /              platform shell
Postgres 16: one server, one database + one login role per app (6). Redis: one small instance per app that needs it.
```

Before Caddy forwards any request to an app, it asks the identity service (`forward_auth`). The answer is one of: no session → sign-in page (or 401 for API calls), no access → 403, or a 60-second pass signed for that app only. Apps verify the pass with `packages/platform-auth-py` and keep their own roles and data.

Details: [docs/architecture.md](docs/architecture.md) and [docs/decisions.md](docs/decisions.md).

## Repository layout

```
apps/          the five applications, imported with full Git history (git subtree)
services/      identity: sign-in, sessions, users, platform roles, per-app access, audit, gateway check
packages/      platform-auth-py: verifies the gateway's signed pass inside each app
infrastructure/caddy        the edge config (route map, gateway, header and cookie rules)
infrastructure/postgres     init script: one database and role per app
scripts/smoke  end-to-end checks of the edge (Caddy + identity + apps)
.github/       one CI workflow per app (path filters), plus the platform workflow
```

Each app keeps its own dependencies and lockfile; there is no shared JavaScript workspace (the apps use Next.js 15 and 16, Tailwind 3 and 4). Each app's own `.github/` folder is inactive here; the root workflows run its tests.

## Keeping apps in sync with their original repos

Feature work continues in the original repositories until each app's cutover. Before integrating an app, pull its latest commits:

```bash
git subtree pull --prefix=apps/time-machine-india https://github.com/Sud2226/time-machine-india main
```

## Development

Identity service:

```bash
cd services/identity
python -m venv .venv && . .venv/bin/activate && pip install -r requirements-dev.txt
pytest -q                                                    # SQLite
TEST_DATABASE_URL=postgresql+psycopg://platform:platform@localhost:5432/platform_test pytest -q
```

First admin account (run once after migrations; prints a one-time password that must be changed at first sign-in):

```bash
python -m app.bootstrap
python -m app.bootstrap --reset-admin   # break-glass reset
```

Edge smoke test against a running stack:

```bash
python scripts/smoke/gateway_smoke.py https://<host> <admin one-time password>
```

## Status

| Phase | State |
|---|---|
| 1. Repository audit | Done |
| 2. Architecture decisions | Done ([docs/decisions.md](docs/decisions.md)) |
| 3. Monorepo with history, per-app CI | Done |
| 4. Identity service, gateway | Done (tested); platform shell UI next |
| 5. App integration (base paths, adapters) | Not started |
| 6–10. Infrastructure, testing, deployment, verification, docs | Not started |
