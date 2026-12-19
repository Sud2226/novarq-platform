#!/usr/bin/env bash
# Nightly backup, installed by deploy/install.sh as /usr/local/bin/novarq-backup (cron 02:30).
# Keeps 14 days of database dumps and 4 weekly copies of the apps' files, in /var/backups/novarq.
# These stay on this server: also keep copies elsewhere (download them, or turn on Hostinger's VPS backups).
set -euo pipefail
ROOT="/opt/novarq-platform"
DEST="/var/backups/novarq"
STAMP="$(date +%Y%m%d-%H%M)"
COMPOSE=(docker compose -f "$ROOT/deploy/docker-compose.prod.yml" --env-file "$ROOT/deploy/.env")
mkdir -p "$DEST"
chmod 700 "$DEST"

"${COMPOSE[@]}" exec -T postgres pg_dump -U postgres -d platform --no-owner | gzip > "$DEST/platform-$STAMP.sql.gz"
"${COMPOSE[@]}" exec -T tm-db pg_dump -U tm -d timemachine --no-owner | gzip > "$DEST/timemachine-$STAMP.sql.gz"
# The other apps' databases, once each is switched on (deploy/update.sh <app>).
PROFILES=",$(grep -E '^COMPOSE_PROFILES=' "$ROOT/deploy/.env" | cut -d= -f2- || true),"
for app in insight dataforge leadpilot workforce; do
  case "$PROFILES" in *",$app,"*)
    "${COMPOSE[@]}" exec -T postgres pg_dump -U postgres -d "$app" --no-owner | gzip > "$DEST/$app-$STAMP.sql.gz" ;;
  esac
done
if [ "$(date +%u)" = "7" ]; then
  docker run --rm -v timemachine_media:/data:ro -v "$DEST":/backup alpine tar czf "/backup/timemachine-media-$STAMP.tgz" -C /data media
  # Uploaded and generated files of the other apps (volumes named novarq_<app>_...).
  for vol in $(docker volume ls -q | grep -E '^novarq_(insight|dataforge|leadpilot|workforce)_' || true); do
    docker run --rm -v "$vol":/data:ro -v "$DEST":/backup alpine tar czf "/backup/$vol-$STAMP.tgz" -C /data .
  done
fi
# Settings and keys: Time Machine's APP_SECRET_KEY is the only way to decrypt its stored Instagram tokens.
tar czf "$DEST/settings-$STAMP.tgz" -C "$ROOT/deploy" .env env secrets && chmod 600 "$DEST/settings-$STAMP.tgz"

find "$DEST" -name '*.sql.gz' -mtime +14 -delete
find "$DEST" -name 'settings-*.tgz' -mtime +14 -delete
find "$DEST" -name 'timemachine-media-*.tgz' -mtime +28 -delete
find "$DEST" -name 'novarq_*.tgz' -mtime +28 -delete
echo "$(date -Is) backup ok: $(ls -1t "$DEST" | head -n 3 | tr '\n' ' ')"
