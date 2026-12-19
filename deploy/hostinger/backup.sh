#!/usr/bin/env bash
# Nightly: Postgres dump (kept 14 days) + rendered media archive on Sundays (kept 4 weeks).
# Installed by install.sh as /usr/local/bin/timemachine-backup with a cron entry at 02:30.
# Hostinger's weekly VPS backups cover the whole server on top of this.
set -euo pipefail
APP_DIR="/opt/time-machine-india"
DEST="/var/backups/timemachine"
STAMP="$(date +%Y%m%d-%H%M)"
mkdir -p "$DEST"
cd "$APP_DIR"
if docker compose version >/dev/null 2>&1; then DC=(docker compose); else DC=(docker-compose); fi
"${DC[@]}" -f deploy/docker-compose.prod.yml --env-file .env exec -T db pg_dump -U tm -d timemachine --no-owner | gzip > "$DEST/db-$STAMP.sql.gz"
if [ "$(date +%u)" = "7" ]; then
  docker run --rm -v timemachine_media:/data:ro -v "$DEST":/backup alpine tar czf "/backup/media-$STAMP.tgz" -C /data media
fi
find "$DEST" -name 'db-*.sql.gz' -mtime +14 -delete
find "$DEST" -name 'media-*.tgz' -mtime +28 -delete
echo "$(date -Is) backup ok: $(ls -1 "$DEST" | tail -n 3 | tr '\n' ' ')"
