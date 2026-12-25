#!/usr/bin/env bash
# Undo an update, or leave the platform entirely.
#   sudo bash deploy/rollback.sh timemachine              # Time Machine's images from before the last update
#   sudo bash deploy/rollback.sh platform                 # identity + launcher from before the last update
#   sudo bash deploy/rollback.sh timemachine-standalone   # stop the platform; run Time Machine on its own, as before
#   sudo bash deploy/rollback.sh insight                  # an app's images from before its last update; if it
#                                                         # was only just switched on, switch it off again
#                                                         # (also dataforge, leadpilot, workforce)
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

app_off() {  # app_off <app> <service...>: stop an app, take it off the launcher, keep its data
  local app=$1; shift
  "${COMPOSE[@]}" exec -T identity python -m app.bootstrap --hide "$app" || true
  "${COMPOSE[@]}" stop "$@" || true
  "${COMPOSE[@]}" rm -f "$@" || true
  local profiles
  profiles="$(grep -E '^COMPOSE_PROFILES=' "$DEPLOY/.env" | cut -d= -f2- | tr ',' '\n' | grep -vx "$app" | paste -sd, - || true)"
  sed -i "s|^COMPOSE_PROFILES=.*|COMPOSE_PROFILES=$profiles|" "$DEPLOY/.env"
  echo "$app is switched off. Its database and files are kept; 'sudo bash deploy/update.sh $app' switches it back on."
}

app_rollback() {  # app_rollback <app> <services...> -- <images...>
  local app=$1; shift
  local services=() images=() seen=""
  for a in "$@"; do if [ "$a" = "--" ]; then seen=1; elif [ -z "$seen" ]; then services+=("$a"); else images+=("$a"); fi; done
  for img in "${images[@]}"; do
    if ! docker image inspect "$img:previous" >/dev/null 2>&1; then
      echo "No earlier version of $app to go back to, so switching it off."
      app_off "$app" "${services[@]}"
      return
    fi
  done
  restore "${services[@]}" -- "${images[@]}"
}

case "${1:-}" in
  insight)   app_rollback insight insight-app -- novarq/insight ;;
  dataforge) app_rollback dataforge dataforge-app -- novarq/dataforge ;;
  leadpilot) app_rollback leadpilot leadpilot-redis leadpilot-api leadpilot-worker leadpilot-beat leadpilot-web \
               -- novarq/leadpilot-api novarq/leadpilot-web ;;
  workforce) app_rollback workforce workforce-redis workforce-api workforce-worker workforce-beat workforce-web \
               -- novarq/workforce-api novarq/workforce-web ;;
  agents)    app_rollback agents agents-qdrant agents-outreach agents-adk agents-voice \
               -- novarq/agents-outreach novarq/agents-adk novarq/agents-voice ;;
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
  *) echo "Usage: $0 timemachine|platform|insight|dataforge|leadpilot|workforce|agents|timemachine-standalone" >&2; exit 2 ;;
esac
