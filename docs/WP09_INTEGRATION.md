# WP09 — Integrate all work packages

**Status:** IN PROGRESS — prior “complete” missed **872-row** corrupt `library/index.json` (393 unique IDs). Rebuilt + `test_catalog_index_integrity.py`.  
**Branch:** `goal/wp09-integration`  
**Base:** `feature/motion-library-bootstrap` @ `da9f073` (WP08 mono best **53.80 mm**)  
**Integration HEAD:** see `STATE.md` snapshot after push

## Merge strategy

1. **Base = bootstrap (#9)** — retains newest WP08 mono stack, goal audit docs, and `real-benchmark` pins (`wp08-verify.json` @ 53.80 mm). Older goal-branch mono experiments were **not** taken.
2. **`origin/goal/wp06-github`** — merge commit `9b7c3c5`: WP06 import-finalize + WP05 StoryPipe adapter + WP07 starter catalog (conflicts: keep bootstrap on `capture.py` / `pose2sim_residual.py`).
3. **`origin/goal/wp04-catalog`** — merge `4033aa0`: catalog index **v2**, `catalog_enrich.py`, `test_catalog_wp04.py`.
4. **Cherry-pick WP01/WP03** — `01ee2d4` (`6dd0f94`, `-X ours` on index/catalog/core): CMU normalize, quality lifecycle, `test_quality_gates.py`; asset-only `f3046eb` skipped (already present).
5. **Cherry-pick WP08 defaults** — `cc60254` (`5a9a2b2`): knee/shoulder Zamp opt-in; `5919d6f` skipped (already on bootstrap).
6. **Cherry-pick WP02** — `cf48e05` (`771c0f9`, `-X ours` on index): `remote.py`, acquire doc; **not** `15685cf` mono bleed.
7. **`origin/goal/wp07-starter`** — trivial merge (STATE only; starter already from wp06 chain).

PRs **#10–#16** remain open against `main`; this branch is the **single integration target** for coordinator merge after CI.

## Conflict resolutions (summary)

| Area | Resolution |
|---|---|
| `motionlib/capture.py`, `pose2sim_residual.py` | Bootstrap (VP wrist blend, kneesho stack) |
| `motionlib/catalog.py` | WP04 v2 over WP01 deltas |
| `library/index.json` | Rebuild from manifests (**393** assets, one row per ID); no duplicate merge-append |
| `docs/PRODUCTION_READINESS.md` | Mono **53.80 mm** (not 54.27) |
| `STATE.md` | Rewritten for WP09 |

## Local verification

| Check | Result |
|---|---|
| `python -m unittest discover` | **106 OK**, 3 skipped |
| `python -m motionlib.cli catalog starter regression` | **9/9 passed** |
| Thresholds | Unchanged (`real_mono_mpjpe_mm` = 50) |
| WP08 mono | **PARTIAL** @ **53.80 mm** FAIL |

## CI

| Run | Workflow | Conclusion | URL |
|---|---|---|---|
| 50469461423 | MotionLib (unittest + community index) | **success** | https://github.com/iamthamanic/motion-lib/actions/runs/50469461423 |
| 50469461390 | validate-motion | **success** | https://github.com/iamthamanic/motion-lib/actions/runs/50469461390 |

Earlier failure (50469088328): starter `CHECKSUM_FAIL` — `*.bvh` gitignore negation was ordered before global `*.bvh`; fixed in `98c7b15`.

## Remaining for WP10–WP14 (user order)

| WP | Focus | Blockers |
|---|---|---|
| **WP10** | **Complete motion library** — 100STYLE batch import (~1215 BVH inbox), provenance | Long-running ingest |
| **WP11** | **Agent usability** — DEV → `TECHNICALLY_VALIDATED`, SERIES → `PRODUCTION_READY`; structured search | Quality lifecycle; no fake approval |
| **WP12** | **StoryPipe real motion transfer** — walk/sit/stand-up/wave/point/dialogue/grasp/transitions | Starter + adapter |
| **WP13** | **GitHub productive E2E** — Import→StoryPipe; PRs to `main` | CI on integration |
| **WP14** | **Fresh-checkout E2E** for prod + dev agents | Docs + CI smoke |

## SKIPPED (unchanged)

Mixamo, Meshy (no key), UAL2, KinemIQ — per `docs/WP02_ACQUIRE.md` and goal audit.