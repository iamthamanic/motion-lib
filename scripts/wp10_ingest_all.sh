#!/usr/bin/env bash
# WP10: full autonomous source ingest + finalize + dedup + catalog rebuild.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PY="${ROOT}/.venv/bin/python"
ML="${PY} -m motionlib.cli"
CACHE="library/_inbox"
LIB="library"
LOG="library/reports/wp10-ingest-all.log"
mkdir -p library/reports "$CACHE"
exec > >(tee -a "$LOG") 2>&1
echo "=== WP10 ingest started $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="
run_source() {
  local src="$1"
  local report="library/reports/import-${src}-wp10.json"
  echo "--- import-source $src ---"
  $ML import-source "$src" --cache "$CACHE" --library "$LIB" --workers 2 \
    --report "$report" || echo "WARN: import-source $src exited non-zero"
  echo "--- import-finalize ($src) ---"
  $ML import-finalize --library "$LIB" --report "$report" || true
}
for src in quaternius accad cmu 100style; do
  run_source "$src"
done
echo "--- dedup-scan ---"
$ML dedup-scan "$LIB" > library/reports/dedup-wp10.json || true
echo "--- catalog build ---"
$ML catalog build "$LIB"
echo "=== WP10 ingest finished $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="