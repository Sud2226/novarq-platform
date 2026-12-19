#!/bin/sh
# API container start: apply migrations, seed reference data (and the demo org if SEED_DEMO is set), serve.
set -e
alembic upgrade head
if [ -n "$SEED_DEMO" ]; then python -m app.seed --demo; else python -m app.seed; fi
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 2 --proxy-headers --forwarded-allow-ips='*'
