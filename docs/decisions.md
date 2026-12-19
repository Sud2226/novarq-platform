# Architecture decisions

Settled on 19 December 2026. Each entry states the decision, why, and what it costs.

## 1. Who the platform is for

NOVARQ's own use: one organisation, no customer sign-up. The identity schema has no tenant layer; each app's own tenant model (LeadPilot workspaces, Insight and Workforce organisations) is mapped to one tenant per app.

## 2. Login: our own identity service

A small FastAPI service (`services/identity`) holds users, server-side sessions, platform roles, per-app access, the app registry, notifications and an append-only audit log. Passwords are Argon2id. The first account is `admin`, with a one-time password generated at install and changed at first sign-in (at least 12 characters; common passwords such as `admin` are refused).

Why not Keycloak, Zitadel or Authelia: Keycloak is the heaviest option on an 8 GB server shared by five apps; Zitadel would need a full OIDC client in four apps; Authelia passes unsigned headers and keeps user admin outside the platform. The service publishes a JWKS and standard JWT claims, so it can be replaced by an OIDC provider later without changing the app adapters.

## 3. Path-based routing

Apps live under `/leadpilot`, `/insight`, `/dataforge`, `/workforce` and `/timemachine` on one domain. Paths work today on `srv2290730.hstgr.cloud` (which cannot have subdomains) and meet acceptance test 5.

Cost: all apps share one browser origin. Mitigations: tokens kept in memory instead of `localStorage`, a strict Content-Security-Policy per app, and a CI check per app that it still works under its prefix (the apps keep changing in their original repos).

## 4. Single sign-on through the gateway

Caddy's `forward_auth` sends every app request to `identity/auth/verify`, which checks the session and the user's access to that app, then returns a 60-second EdDSA-signed pass whose audience is that one app. Apps trust only the signed pass (`packages/platform-auth-py`), never plain headers. Caddy deletes any `X-Platform-*` header a browser sends and strips the platform cookie before forwarding to an app.

Apps with their own users (LeadPilot, Insight, Workforce) exchange the pass for their native session, so their roles and LeadPilot's row-level security keep working. DataForge and Time Machine read the pass on each request.

## 5. One Postgres server, one database and role per app

Table names collide across apps (`users` and `audit_logs` in four apps each), and each app runs its own migrations, so schemas inside one database were rejected. No role is a superuser, none can connect to another app's database, and LeadPilot's role cannot bypass row-level security (`infrastructure/postgres/init`). Redis: one small instance per app that uses it, because Redis database numbers are not an access boundary.

## 6. Monorepo with full history, apps kept independent

The five repos were imported with `git subtree` (all 17 original commits kept). Each app keeps its own lockfile, Dockerfile, compose file and CI workflow, and can be released and rolled back alone. The original repos stay untouched until the monorepo is accepted.

## 7. Images built in CI, not on the server

Building Next.js images needs more memory than the server can spare while five apps run. Images are built in GitHub Actions, pushed to GHCR, and pulled by the server; the last three tags per app are kept for rollback.
