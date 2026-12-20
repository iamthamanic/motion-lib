# Agent Runbook — MotionLib catalog (G4)

Copy-paste commands verified on `feature/motion-library-bootstrap` against repo `library/` (schema `motionlib.library.index/2`, **3716** assets).

Hard policy: do **not** loosen mono/multicam/synth thresholds; Mixamo/Meshy stay **SKIPPED**; no secrets; no force-push `main`.

Related: [`CATALOG_AGENT.md`](CATALOG_AGENT.md) · [`WP11_AGENT_USABILITY.md`](WP11_AGENT_USABILITY.md) · [`CI.md`](CI.md) · [`MOTIONLIB_READY_PLAN.md`](MOTIONLIB_READY_PLAN.md)

---

## 1. Environment

```bash
cd /path/to/motion-lib
source .venv/bin/activate
# Entry points (equivalent):
#   motionlib catalog …
#   python -m motionlib catalog …
```

Index root for agents: **`library/index.json`** (git catalog). Studio may also merge `~/.motionlib` sandbox — prefer `--index library/index.json` for reproducible search.

---

## 2. Catalog discovery (verified)

```bash
# Stats — expect ~3498 TECHNICALLY_VALIDATED, ~194 SERIES_CANDIDATE, 0 PRODUCTION_READY
motionlib catalog stats

# Default search = development path (TECHNICALLY_VALIDATED). Not empty on this branch.
motionlib catalog search "walk" --limit 5
motionlib catalog search "wave" --region hands --limit 5

# Explicit aliases
motionlib catalog search "walk" --dev --limit 5
motionlib catalog search "walk" --all --limit 5          # all qualities
motionlib catalog search "gesture" --production          # PRODUCTION_READY only (empty until visual_approved)
motionlib catalog search "punch" --series --limit 5      # SERIES_CANDIDATE

# Show one asset
motionlib catalog show 00000000000a
```

Python equivalent (API still defaults `production_only=True` — use filters for dev):

```python
from pathlib import Path
from motionlib.catalog import CatalogFilter, load_index, search_index

idx = load_index(Path("library/index.json"))
hits = search_index(
    idx,
    "walk",
    filters=CatalogFilter(quality_status=["TECHNICALLY_VALIDATED"], production_only=False),
)
```

---

## 3. Validate / starter (cheap smoke)

```bash
# Package technical checks (fast)
motionlib validate 00000000000a

# Starter catalog regression — expect passed=9 failed=0
motionlib catalog starter regression
```

Acceptance (`motionlib acceptance <id>`) is heavier; use when needed, not on every agent turn.

---

## 4. CI workflows agents should know

| Workflow | When agents trigger / care |
|---|---|
| `test.yml` | push / PR — unit tests |
| `validate-motion.yml` | library changes / dispatch — schemas, checksums, acceptance fail-closed |
| `update-library-index.yml` | manifest push / dispatch — rebuild `library/index.json` |
| `process-motion.yml` | dispatch — video → artifact (no raw in git) |
| `publish-motion.yml` | dispatch — artifact → `library/assets/<id>` + index |
| `import-source.yml` | dispatch — batch import (Mixamo/Meshy remain policy-SKIPPED) |
| `wp13-github-e2e.yml` | PR / dispatch — remote fetch proof |
| `wp14-fresh-e2e.yml` / `source-import-pipeline.yml` | dispatch — E2E import proofs |

Sparse clone (no full history): see [`CI.md`](CI.md).

---

## 5. Quality paths (do not confuse)

| Path | CLI | Status | This branch |
|---|---|---|---|
| **Development (default CLI)** | `catalog search …` or `--dev` | `TECHNICALLY_VALIDATED` | **~3498** |
| Series candidate | `--series` | `SERIES_CANDIDATE` / pending visual | **~194** |
| Series production | `--production` | `PRODUCTION_READY` | **0** (correct until human `visual_approved`) |
| Everything | `--all` | any | 3716 |

Empty `--production` search is **not** a bug while count is 0. Empty **default** search was a bug (fixed G4): defaults now use the development path.

---

## 6. Honest recognition note

Real mono MPJPE **53.127 mm FAIL** (≤50); synth/multicam PASS; Mixamo/Meshy **SKIPPED**. Library ingest is unblocked; do **not** claim full WP08 video-recognition production approval.
