#!/usr/bin/env bash
# Pull the latest code and redeploy. Data, secrets and certificates are kept.
set -euo pipefail
APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$APP_DIR"
if [ -d .git ]; then
  git pull --ff-only
fi
if docker compose version >/dev/null 2>&1; then DC=(docker compose); else DC=(docker-compose); fi
"${DC[@]}" -f deploy/docker-compose.prod.yml --env-file .env up -d --build --remove-orphans
docker image prune -f >/dev/null
"${DC[@]}" -f deploy/docker-compose.prod.yml --env-file .env ps
