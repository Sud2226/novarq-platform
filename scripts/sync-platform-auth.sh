#!/usr/bin/env bash
# Copies the shared pass verifier (packages/platform-auth-py) into each integrated app's backend, so each
# app still builds from its own folder. Run after changing the package; CI fails if a copy is out of date.
#   bash scripts/sync-platform-auth.sh          # write the copies
#   bash scripts/sync-platform-auth.sh --check  # exit 1 if any copy differs
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SRC="$ROOT/packages/platform-auth-py/novarq_platform_auth/__init__.py"
TARGETS=(
  "$ROOT/apps/time-machine-india/backend/app/platform_auth.py"
  "$ROOT/apps/novarq-insight/backend/app/platform_auth.py"
)
status=0
for t in "${TARGETS[@]}"; do
  want="$( { printf '# Copied from packages/platform-auth-py by scripts/sync-platform-auth.sh. Do not edit here.\n'; cat "$SRC"; } )"
  if [ "${1:-}" = "--check" ]; then
    if [ ! -f "$t" ] || [ "$(cat "$t")" != "$want" ]; then echo "out of date: ${t#$ROOT/}"; status=1; fi
  else
    printf '%s\n' "$want" > "$t"
    echo "wrote ${t#$ROOT/}"
  fi
done
exit $status
