# MotionLib — agent state (live)

> Agents must update this file at least every **15 minutes** while working, and after every completed work package. Timestamps are **UTC**. See [`docs/GIT_PERSISTENCE.md`](docs/GIT_PERSISTENCE.md).

## Native Goal

**Motion-Lib Production Readiness & Integration (WP09–WP14)**

| Field | Value |
|---|---|
| Goal status | **active** (`UpdateGoal` — not complete) |
| Goal-ID | conversation-native goal |
| WP11–WP14 | Definitions restored from prior mis-labeling in integration docs |

| WP | Name | Status |
|---|---|---|
| WP09 | Integration | **IN PROGRESS** (catalog index fix) |
| WP10 | Complete motion library | PENDING (large ingest on `goal/wp10-complete`) |
| WP11 | Agent usability | PENDING (code cherry-picked into WP13; manifests separate) |
| WP12 | StoryPipe real motion transfer | **COMPLETE** (cherry-picked into WP13) |
| WP13 | GitHub productive library E2E | **IN PROGRESS** |
| WP14 | Fresh-checkout E2E (prod + dev agents) | PENDING |

WP08 mono: **PARTIAL** (**53.80 mm**), non-blocking, no mono work in this goal.

## Snapshot

| Field | Value |
|---|---|
| Updated (UTC) | 2026-12-19T10:05:00Z |
| Branch | `goal/wp13-github` |
| HEAD | (see `git rev-parse HEAD` after push) |
| Base | `origin/goal/wp09-integration` @ `eee5fb0` |
| Working tree | WP13 github fetch + E2E proof + WP12 adapter |

## Current task

WP13: Import→Publish→GitHub retrieve→StoryPipe load proof; push + PR

## WP13 (GitHub productive library)

| Item | Value |
|---|---|
| Doc | [`docs/WP13_GITHUB.md`](docs/WP13_GITHUB.md) |
| Fetch | `motionlib/catalog fetch` + `motionlib.github_catalog` |
| StoryPipe | `retrieve_published_motion()` on adapter |
| E2E subset | CMU `max_files=1` (not full 100STYLE; WP10 continues separately) |
| Proof | `scripts/wp13_github_proof.py` → `benchmarks/results/wp13-github/` |

## WP09 (integration)

| Item | Value |
|---|---|
| Status | Index fix on integration; CI **50472190119** green |
| Catalog | **393** assets; `test_catalog_index_integrity.py` |
| Mono | **53.80 mm** FAIL (threshold 50 unchanged) |

## Progress

- [x] Branch `goal/wp13-github` from `origin/goal/wp09-integration`
- [x] Cherry-pick WP12 StoryPipe motion transfer (`9584e9b`)
- [ ] WP13: github catalog fetch + unittest + local E2E proof
- [ ] Push branch + open PR → `goal/wp09-integration` (then coordinator → `main`)
- [ ] WP10: 100STYLE remaining ingest (separate branch)

## Quality matrix

| Metric | Status | Value | Target |
|---|---|---:|---:|
| Synth spatial MPJPE | PASS | 6.60 mm | ≤10 |
| Real mono MPJPE | FAIL | **53.80 mm** | ≤50 |
| Real multicam MPJPE | PASS | 21.27 mm | ≤25 |
| Mixamo / Meshy / UAL2 / KinemIQ | SKIPPED | policy / gates | — |

## Test results

- (pending WP13 commit) `python -m unittest discover`

## Errors

- None

## Next step

Run unittest + wp13 proof; commit; push; trigger CI

## Push / sync log

| UTC | Event |
|---|---|
| 2026-12-19T10:05:00Z | WP13 branch opened; WP12 cherry-pick (adapter) |
| 2026-12-19T09:45:30Z | WP09 pushed `eee5fb0`; CI 50472190119 success |