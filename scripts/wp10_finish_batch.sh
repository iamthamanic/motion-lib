#!/usr/bin/env bash
# Finish WP10: imports (resume) → finalize per source → dedup → catalog build.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
ML="${ROOT}/.venv/bin/python -m motionlib.cli"
CACHE=library/_inbox
LIB=library
LOG=library/reports/wp10-finish-batch.log
mkdir -p library/reports
exec >>"$LOG" 2>&1
echo "=== wp10_finish_batch $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="
import_src() {
  local src="${1:?source name required}"
  local rep="library/reports/import-${src}-wp10.json"
  echo "--- import-source ${src} ---"
  $ML import-source "${src}" --cache "$CACHE" --library "$LIB" --workers 2 --report "$rep"
  echo "--- import-finalize ${src} ---"
  $ML import-finalize --library "$LIB" --report "$rep"
}
import_src 100style
import_src cmu
echo "--- dedup-scan ---"
$ML dedup-scan "$LIB" > library/reports/dedup-wp10.json
echo "--- catalog build ---"
$ML catalog build "$LIB"
.venv/bin/python scripts/wp10_summary.py
echo "=== done $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="