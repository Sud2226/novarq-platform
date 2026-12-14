#!/usr/bin/env sh
# Backs up Postgres (pg_dump custom format) and the object-store volume into ./backups/<timestamp>/.
# Restore steps are in the README ("Backup and restore").
set -e
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
ts=$(date +%Y%m%d-%H%M%S)
out="backups/$ts"
mkdir -p "$out"
docker compose exec -T postgres pg_dump -U "${POSTGRES_USER:-novarq}" -Fc "${POSTGRES_DB:-novarq}" > "$out/db.dump"
volume=$(docker volume ls -q | grep '_objdata$' | head -n 1)
docker run --rm -v "$volume:/data:ro" -v "$PWD/$out:/backup" alpine tar czf /backup/objects.tgz -C /data .
echo "Backup written to $out. Files are encrypted at rest, so keep ENCRYPTION_KEY backed up separately."
