#!/usr/bin/env bash
# Keep CMU/ACCAD imports alive; run release pipeline when both reports exist.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
ML="${ROOT}/.venv/bin/python -m motionlib.cli"
LOG=library/reports/wp10-watch.log
mkdir -p library/reports
exec >>"$LOG" 2>&1

cmu_rep=library/reports/import-cmu-wp10.json
accad_rep=library/reports/import-accad-wp10-rerun.json

ensure_cmu() {
  if pgrep -f 'motionlib.cli import-source cmu' >/dev/null 2>&1; then
    return 0
  fi
  echo "restart cmu $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  nohup "${ROOT}/.venv/bin/python" -m motionlib.cli import-source cmu \
    --cache library/_inbox --library library --workers 8 \
    --report "${cmu_rep}" >> library/reports/import-cmu.log 2>&1 &
}

ensure_accad() {
  if [[ -f "${accad_rep}" ]]; then
    return 0
  fi
  if pgrep -f 'motionlib.cli import-source accad' >/dev/null 2>&1; then
    return 0
  fi
  echo "restart accad $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  nohup "${ROOT}/.venv/bin/python" -m motionlib.cli import-source accad \
    --cache library/_inbox --library library --workers 2 \
    --report "${accad_rep}" >> library/reports/import-accad-rerun.log 2>&1 &
}

state_line() {
  "${ROOT}/.venv/bin/python" - <<'PY'
import json, time
from pathlib import Path
root = Path("library")
for src in ("cmu", "accad"):
    p = root / f"_inbox/{src}/_ingest_state.json"
    n = 0
    if p.is_file():
        for _ in range(5):
            try:
                n = len(json.loads(p.read_text()).get("done", {}))
                break
            except Exception:
                time.sleep(0.3)
    print(f"{src}={n}", end=" ")
print("")
PY
}

echo "=== watch start $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="
while true; do
  ensure_cmu
  ensure_accad
  state_line
  if [[ -f "${cmu_rep}" && -f "${accad_rep}" ]]; then
    echo "reports ready $(date -u +%Y-%m-%dT%H:%M:%SZ)"
    break
  fi
  sleep 120
done

echo "=== finalize accad ==="
"${ML}" import-finalize --library library --report "${accad_rep}"
echo "=== finalize cmu ==="
"${ML}" import-finalize --library library --report "${cmu_rep}"

# Remaining staging (100style leftovers, etc.)
while true; do
  n=$(find library/_import_staging/assets -name manifest.json 2>/dev/null | wc -l | tr -d ' ')
  [[ "${n}" -eq 0 ]] && break
  echo "staging_left ${n} batch finalize"
  "${ML}" import-finalize --library library --report library/reports/import-finalize-latest.json \
    || "${ML}" import-finalize --library library --report library/reports/import-100style-wp10.json \
    || true
  sleep 5
  n2=$(find library/_import_staging/assets -name manifest.json 2>/dev/null | wc -l | tr -d ' ')
  [[ "${n2}" -ge "${n}" ]] && break
done

echo "=== dedup-scan ==="
"${ML}" dedup-scan library > library/reports/dedup-wp10.json
echo "=== catalog build ==="
"${ML}" catalog build library
"${ROOT}/.venv/bin/python" -m unittest test_catalog_index_integrity -v
"${ROOT}/.venv/bin/python" scripts/wp10_summary.py
touch library/reports/wp10-pipeline-complete.marker
echo "=== watch pipeline done $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="