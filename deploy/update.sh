#!/usr/bin/env bash
# Update one part of the platform without touching the others, or switch on one of the other apps.
#   sudo bash deploy/update.sh platform      # identity service, launcher, Caddy (run this first after a pull)
#   sudo bash deploy/update.sh timemachine   # Time Machine's API, workers and web
#   sudo bash deploy/update.sh insight       # NOVARQ Insight      } the first run switches the app on:
#   sudo bash deploy/update.sh dataforge     # NOVARQ DataForge    } creates its secrets, starts it, and
#   sudo bash deploy/update.sh leadpilot     # LeadPilot AI        } puts it on the launcher once it
#   sudo bash deploy/update.sh workforce     # NOVARQ AI Workforce } answers its health check
#   sudo bash deploy/update.sh agents        # Agent Lab (POC)     } (API keys: deploy/env/agents.env)
# The images in use before the update are kept as :previous, so deploy/rollback.sh can put them back.
# Data volumes are never removed.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEPLOY="$ROOT/deploy"
ENV_FILE="$DEPLOY/.env"
COMPOSE=(docker compose -f "$DEPLOY/docker-compose.prod.yml" --env-file "$ENV_FILE")
[ "$(id -u)" -eq 0 ] || { echo "Run as root." >&2; exit 1; }
[ -f "$ENV_FILE" ] || { echo "$ENV_FILE is missing: run deploy/install.sh first." >&2; exit 1; }

say() { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
die() { printf '\033[1;31mxx %s\033[0m\n' "$*" >&2; exit 1; }

APP="${1:-}"
PROFILE=""; SECRETS=(); HEALTH=""
case "$APP" in
  timemachine) SERVICES=(tm-api tm-worker tm-publisher tm-beat tm-web); BUILD=(tm-api tm-web)
               IMAGES=(novarq/timemachine-backend novarq/timemachine-web) ;;
  platform)    SERVICES=(identity platform-shell caddy); BUILD=(identity platform-shell)
               IMAGES=(novarq/identity novarq/platform-shell) ;;
  insight)     SERVICES=(insight-app); BUILD=(insight-app); IMAGES=(novarq/insight)
               PROFILE=insight; SECRETS=(INSIGHT_SECRET_KEY); HEALTH=http://insight-app:8000/api/health ;;
  dataforge)   SERVICES=(dataforge-app); BUILD=(dataforge-app); IMAGES=(novarq/dataforge)
               PROFILE=dataforge; HEALTH=http://dataforge-app:8000/api/health ;;
  leadpilot)   SERVICES=(leadpilot-redis leadpilot-api leadpilot-worker leadpilot-beat leadpilot-web)
               BUILD=(leadpilot-api leadpilot-web); IMAGES=(novarq/leadpilot-api novarq/leadpilot-web)
               PROFILE=leadpilot; SECRETS=(LEADPILOT_SECRET_KEY); HEALTH=http://leadpilot-api:8000/api/health ;;
  workforce)   SERVICES=(workforce-redis workforce-api workforce-worker workforce-beat workforce-web)
               BUILD=(workforce-api workforce-web); IMAGES=(novarq/workforce-api novarq/workforce-web)
               PROFILE=workforce; SECRETS=(WORKFORCE_SECRET_KEY WORKFORCE_ENCRYPTION_KEY)
               HEALTH=http://workforce-api:8000/api/health ;;
  agents)      SERVICES=(agents-qdrant agents-outreach agents-adk agents-voice)
               BUILD=(agents-outreach agents-adk agents-voice)
               IMAGES=(novarq/agents-outreach novarq/agents-adk novarq/agents-voice)
               PROFILE=agents; HEALTH=http://agents-outreach:8501/agents/outreach/_stcore/health ;;
  *) echo "Usage: $0 platform|timemachine|insight|dataforge|leadpilot|workforce|agents" >&2; exit 2 ;;
esac

set_env() { if grep -qE "^$1=" "$ENV_FILE"; then sed -i "s|^$1=.*|$1=$2|" "$ENV_FILE"; else echo "$1=$2" >> "$ENV_FILE"; fi; }
get_env() { grep -E "^$1=" "$ENV_FILE" | tail -1 | cut -d= -f2- || true; }

cd "$ROOT"
if [ -d .git ]; then
  say "Fetching the latest code"
  git pull --ff-only
fi

if [ -z "$(get_env PRIMARY_DOMAIN)" ]; then
  # The first name in PLATFORM_DOMAIN (e.g. novarq-ai.tech): Caddy answers to it inside the server too.
  set_env PRIMARY_DOMAIN "$(get_env PLATFORM_DOMAIN | cut -d, -f1 | tr -d ' "')"
fi

if [ -n "$PROFILE" ]; then
  # First run for this app: its own secrets (kept in deploy/.env, mode 600; never printed) and its profile.
  for name in "${SECRETS[@]}"; do
    if [ -z "$(get_env "$name")" ]; then
      if [ "$name" = WORKFORCE_ENCRYPTION_KEY ]; then
        value="$(python3 -c 'import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())')"
      else
        value="$(openssl rand -hex 32)"
      fi
      set_env "$name" "$value"
      echo "Created $name in deploy/.env."
    fi
  done
  profiles="$(get_env COMPOSE_PROFILES)"
  case ",$profiles," in
    *",$PROFILE,"*) ;;
    *) set_env COMPOSE_PROFILES "${profiles:+$profiles,}$PROFILE"; echo "Switched on $PROFILE (COMPOSE_PROFILES=$(get_env COMPOSE_PROFILES))." ;;
  esac
  chmod 600 "$ENV_FILE"
fi

if [ "$APP" = agents ] && [ ! -f "$DEPLOY/env/agents.env" ]; then
  # API keys for the agents, kept out of git. Empty values: the agent asks for a key on its own page instead.
  mkdir -p "$DEPLOY/env"
  install -m 600 "$DEPLOY/agents.env.example" "$DEPLOY/env/agents.env"
  echo "Created deploy/env/agents.env: add your API keys there (nano $DEPLOY/env/agents.env), then run this again."
fi

for img in "${IMAGES[@]}"; do
  docker image inspect "$img:latest" >/dev/null 2>&1 && docker image tag "$img:latest" "$img:previous"
done

say "Building ${BUILD[*]} (the running apps keep serving)"
"${COMPOSE[@]}" build "${BUILD[@]}"
if [ "$APP" = platform ]; then
  "${COMPOSE[@]}" run --rm --no-deps identity alembic upgrade head
fi

# Other apps on this server (PavitraRishta, LOS) join Caddy to their own Docker networks with
# `docker network connect`. A recreated Caddy container loses those, so note them now and join them again after.
CADDY_NETS=""
if [ "$APP" = platform ]; then
  cid="$("${COMPOSE[@]}" ps -q caddy 2>/dev/null || true)"
  if [ -n "$cid" ]; then
    CADDY_NETS="$(docker inspect -f '{{range $k, $v := .NetworkSettings.Networks}}{{$k}} {{end}}' "$cid")"
  fi
fi

say "Starting ${SERVICES[*]}"
"${COMPOSE[@]}" up -d --no-deps "${SERVICES[@]}"
if [ "$APP" = platform ]; then
  cid="$("${COMPOSE[@]}" ps -q caddy)"
  for net in $CADDY_NETS; do
    if docker network inspect "$net" >/dev/null 2>&1 \
       && ! docker inspect -f '{{range $k, $v := .NetworkSettings.Networks}}{{$k}} {{end}}' "$cid" | grep -qw -- "$net"; then
      if docker network connect "$net" "$cid"; then echo "Caddy rejoined the $net network."
      else echo "WARNING: Caddy couldn't rejoin the $net network; sites served from it may show 502." >&2; fi
    fi
  done
  install -m 755 "$DEPLOY/backup.sh" /usr/local/bin/novarq-backup
  sed -i "s|^ROOT=.*|ROOT=\"$ROOT\"|" /usr/local/bin/novarq-backup
  # Pick up Caddyfile changes from the pull without dropping connections.
  "${COMPOSE[@]}" exec -T caddy caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile
fi

if [ -n "$HEALTH" ]; then
  say "Waiting for $APP to answer"
  ok=""
  for _ in $(seq 1 60); do
    if "${COMPOSE[@]}" exec -T identity python -c "import urllib.request; urllib.request.urlopen('$HEALTH', timeout=4)" \
         >/dev/null 2>&1; then ok=1; break; fi
    sleep 5
  done
  if [ -z "$ok" ]; then
    "${COMPOSE[@]}" ps "${SERVICES[@]}"
    "${COMPOSE[@]}" logs --tail 60 "${SERVICES[@]}"
    die "$APP didn't answer $HEALTH (logs above). It stays off the launcher. To undo: sudo bash $DEPLOY/rollback.sh $APP"
  fi
  "${COMPOSE[@]}" exec -T identity python -m app.bootstrap --show "$APP" \
    || echo "Couldn't add $APP to the launcher. Run 'sudo bash deploy/update.sh platform' first, then this again."
fi

docker image prune -f >/dev/null
"${COMPOSE[@]}" ps "${SERVICES[@]}"
printf '\n\033[1;32m✔ %s updated.\033[0m\n' "$APP"
