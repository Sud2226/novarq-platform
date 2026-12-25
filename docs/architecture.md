# Architecture

## Route map

| Public path | Upstream | Prefix | Platform check |
|---|---|---|---|
| `/`, `/login`, `/logout`, `/account`, `/profile`, `/settings`, `/admin/*` | platform-shell :3000 | kept | Login page public; the rest needs a session; `/admin` needs an admin |
| `/auth/*` | identity :8000 | kept | Public, rate-limited. `/auth/verify` answers 404 from outside |
| `/leadpilot/api/*` | leadpilot-api :8000 | stripped | Session + LeadPilot access |
| `/leadpilot/*` | leadpilot-web :3000 | kept | Same |
| `/insight/*` | insight-app :8000 | stripped | Session + Insight access |
| `/dataforge/*` | dataforge-app :8000 | stripped | Session + DataForge access |
| `/workforce/api/v1/hooks/*` | workforce-api :8000 | stripped | None (secret token in the URL) |
| `/workforce/api/*` with `X-API-Key` | workforce-api :8000 | stripped | None (the app checks the key) |
| `/workforce/api/*` | workforce-api :8000 | stripped | Session + Workforce access |
| `/workforce/*` | workforce-web :3000 | kept | Same |
| `/timemachine/media/*`, `/timemachine/api/instagram/callback` | tm-api :8000 | stripped | None (Instagram fetches media; Meta redirects) |
| `/timemachine/api/*` | tm-api :8000 | stripped | Session + Time Machine access |
| `/timemachine/*` | tm-web :3000 | kept | Same |
| `/agents`, `/agents/` | Caddy file server (`infrastructure/caddy/agents/index.html`) | | Session + Agent Lab access |
| `/agents/outreach/*` | agents-outreach :8501 | kept | Same |
| `/agents/adk/*` | agents-adk :8000 | kept | Same |
| `/agents/voice/*` | agents-voice :8501 | kept | Same |
| `/api/*` and anything unmatched under an app | 404 | | |

Config: `infrastructure/caddy/Caddyfile`. Checked end to end by `scripts/smoke/gateway_smoke.py` (30 checks).

One Caddy detail matters: inside a `handle` block, `uri strip_prefix` always runs before `forward_auth`, so the gate sends `X-Forwarded-Uri` from `{http.request.orig_uri}`.

## Gateway check (`GET /auth/verify`)

| Situation | API request | Page request |
|---|---|---|
| No or expired session | 401 | 302 to `/login?next=…` |
| Password must be changed | 403 | 302 to `/account/password?next=…` |
| No access to this app | 403 | 302 to `/?denied=<app>` |
| App in maintenance (non-admin) | 503 + message | 302 to `/?maintenance=<app>` |
| Read-only access, non-GET method | 403 | 403 |
| Allowed | 200 + `X-Platform-User`, `X-Platform-App-Role`, `X-Platform-Assertion` | same |

A request counts as an API call when its path after the prefix starts with `/api`, or when it doesn't accept `text/html`.

## Roles

Platform roles: `super_admin`, `platform_admin`, `app_admin`, `manager`, `standard`, `read_only`. Only the first two reach the admin APIs; only a super admin can create or change a super admin; the last active super admin can't be demoted or disabled.

Per-app access levels: `read_only`, `standard`, `manager`, `admin` (no row = no access). A super admin has `admin` in every app. The level travels in the pass as `role`, and each app adapter maps it to the app's own roles:

| Level | LeadPilot | Insight | DataForge | Workforce | Time Machine |
|---|---|---|---|---|---|
| read_only | viewer (to add) or GET-only | Viewer | viewer (new) | Viewer | GET-only |
| standard | rep | Editor | editor (new) | Operations Executive | full studio |
| manager | manager | Editor | editor (new) | Department Manager | full studio |
| admin | admin | Admin | admin (new) | Organisation Admin | full studio |

## Identity service API

| Endpoint | Who |
|---|---|
| `POST /auth/login`, `POST /auth/logout`, `GET /auth/session`, `POST /auth/password` | anyone / signed-in |
| `GET /auth/jwks` | public (apps fetch it on the internal network) |
| `GET /auth/me/apps`, `PUT/DELETE /auth/me/favorites/{app}`, `GET /auth/me/activity`, `GET /auth/me/notifications`, `PATCH /auth/me/profile` | signed-in |
| `GET/POST /auth/admin/users`, `PATCH /auth/admin/users/{id}`, `PUT …/grants`, `POST …/reset-password`, `POST …/revoke-sessions` | platform admins |
| `GET /auth/admin/apps`, `PATCH /auth/admin/apps/{slug}`, `GET /auth/admin/audit`, `GET /auth/admin/health`, `POST /auth/admin/notifications` | platform admins |

State-changing calls need the session's CSRF token in `X-CSRF-Token`, and cross-site `Origin` headers are refused. Sessions: `__Host-nvq_session` cookie (HttpOnly, Secure, SameSite=Lax), 8 hours idle, 7 days absolute, stored server-side as a SHA-256 hash. Sign-in: 10 attempts a minute per IP; 8 failures lock an account for 15 minutes.

## Data

One Postgres 16 server; databases `platform`, `leadpilot`, `insight`, `dataforge`, `workforce`, `timemachine`, each owned by its own non-superuser role with a connection cap (`infrastructure/postgres/init`). All five app suites pass against this layout. The platform audit log is append-only (a trigger refuses UPDATE and DELETE).
