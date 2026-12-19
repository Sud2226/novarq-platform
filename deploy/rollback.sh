#!/usr/bin/env bash
# Undo an update, or leave the platform entirely.
#   sudo bash deploy/rollback.sh timemachine              # Time Machine's images from before the last update
#   sudo bash deploy/rollback.sh platform                 # identity + launcher from before the last update
#   sudo bash deploy/rollback.sh timemachine-standalone   # stop the platform; run Time Machine on its own, as before
# Data volumes are never removed by this script.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEPLOY="$ROOT/deploy"
COMPOSE=(docker compose -f "$DEPLOY/docker-compose.prod.yml" --env-file "$DEPLOY/.env")
TM_OLD=/opt/time-machine-india
[ "$(id -u)" -eq 0 ] || { echo "Run as root." >&2; exit 1; }

restore() {  # restore <service...> -- <image...>
  local services=() images=() seen=""
  for a in "$@"; do if [ "$a" = "--" ]; then seen=1; elif [ -z "$seen" ]; then services+=("$a"); else images+=("$a"); fi; done
  for img in "${images[@]}"; do
    docker image inspect "$img:previous" >/dev/null 2>&1 || { echo "No previous image for $img: nothing to roll back to." >&2; exit 1; }
    docker image tag "$img:previous" "$img:latest"
  done
  "${COMPOSE[@]}" up -d --no-deps --no-build "${services[@]}"
  "${COMPOSE[@]}" ps "${services[@]}"
}

case "${1:-}" in
  timemachine) restore tm-api tm-worker tm-publisher tm-beat tm-web -- novarq/timemachine-backend novarq/timemachine-web ;;
  platform)    restore identity platform-shell -- novarq/identity novarq/platform-shell ;;
  timemachine-standalone)
    echo "Stopping the platform (data volumes stay)…"
    "${COMPOSE[@]}" down --remove-orphans
    if [ -f "$TM_OLD/deploy/hostinger/update.sh.before-platform" ]; then
      mv -f "$TM_OLD/deploy/hostinger/update.sh.before-platform" "$TM_OLD/deploy/hostinger/update.sh"
    fi
    rm -f /etc/cron.d/novarq-backup
    if [ -x /usr/local/bin/timemachine-backup ]; then
      echo "30 2 * * * root /usr/local/bin/timemachine-backup >> /var/log/timemachine-backup.log 2>&1" > /etc/cron.d/timemachine-backup
    fi
    echo "Starting Time Machine on its own…"
    docker compose -f "$TM_OLD/deploy/docker-compose.prod.yml" --env-file "$TM_OLD/.env" up -d
    echo "Done: Time Machine runs standalone again at https://$(hostname -f)/"
    ;;
  *) echo "Usage: $0 timemachine|platform|timemachine-standalone" >&2; exit 2 ;;
esac
