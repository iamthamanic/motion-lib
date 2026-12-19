#!/usr/bin/env bash
# WP10 / Release 99%: all autonomous sources → finalize → dedup → catalog (checkpointed ingest).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
ML="${ROOT}/.venv/bin/python -m motionlib.cli"
CACHE=library/_inbox
LIB=library
WORKERS="${WP10_WORKERS:-3}"
LOG=library/reports/wp10-release-pipeline.log
mkdir -p library/reports
exec >>"$LOG" 2>&1

import_one() {
  local src="${1:?source}"
  local rep="library/reports/import-${src}-wp10.json"
  echo "=== import-source ${src} $(date -u +%Y-%m-%dT%H:%M:%SZ) workers=${WORKERS} ==="
  "${ML}" import-source "${src}" --cache "${CACHE}" --library "${LIB}" --workers "${WORKERS}" --report "${rep}"
  echo "=== import-finalize ${src} ==="
  "${ML}" import-finalize --library "${LIB}" --report "${rep}"
}

for src in quaternius accad 100style cmu; do
  import_one "${src}"
done

echo "=== dedup-scan ==="
"${ML}" dedup-scan "${LIB}" > library/reports/dedup-wp10.json
echo "=== catalog build ==="
"${ML}" catalog build "${LIB}"
"${ROOT}/.venv/bin/python" -m unittest test_catalog_index_integrity -v
"${ROOT}/.venv/bin/python" scripts/wp10_summary.py
echo "=== WP10 pipeline done $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="