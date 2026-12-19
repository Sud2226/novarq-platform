#!/usr/bin/env bash
# Update one part of the platform without touching the others.
#   sudo bash deploy/update.sh timemachine   # Time Machine's API, workers and web
#   sudo bash deploy/update.sh platform      # identity service, launcher, Caddy
# The images in use before the update are kept as :previous, so deploy/rollback.sh can put them back.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEPLOY="$ROOT/deploy"
COMPOSE=(docker compose -f "$DEPLOY/docker-compose.prod.yml" --env-file "$DEPLOY/.env")
[ "$(id -u)" -eq 0 ] || { echo "Run as root." >&2; exit 1; }

case "${1:-}" in
  timemachine) SERVICES=(tm-api tm-worker tm-publisher tm-beat tm-web); BUILD=(tm-api tm-web);
               IMAGES=(novarq/timemachine-backend novarq/timemachine-web) ;;
  platform)    SERVICES=(identity platform-shell caddy); BUILD=(identity platform-shell);
               IMAGES=(novarq/identity novarq/platform-shell) ;;
  *) echo "Usage: $0 timemachine|platform" >&2; exit 2 ;;
esac

cd "$ROOT"
if [ -d .git ]; then git pull --ff-only; fi

for img in "${IMAGES[@]}"; do
  docker image inspect "$img:latest" >/dev/null 2>&1 && docker image tag "$img:latest" "$img:previous"
done

"${COMPOSE[@]}" build "${BUILD[@]}"
if [ "$1" = platform ]; then
  "${COMPOSE[@]}" run --rm --no-deps identity alembic upgrade head
fi
"${COMPOSE[@]}" up -d --no-deps "${SERVICES[@]}"
docker image prune -f >/dev/null
"${COMPOSE[@]}" ps "${SERVICES[@]}"
