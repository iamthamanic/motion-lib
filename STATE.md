# MotionLib — agent state (live)

> Agents must update this file at least every **15 minutes** while working, and after every completed work package. Timestamps are **UTC**. See [`docs/GIT_PERSISTENCE.md`](docs/GIT_PERSISTENCE.md).

## Snapshot

| Field | Value |
|---|---|
| Updated (UTC) | 2026-12-19T08:28:04Z |
| Branch | `goal/wp07-starter` |
| HEAD | `6d3b52394b483c6580853f090e82d659aa04ddd6` |
| PR | [#9](https://github.com/iamthamanic/motion-lib/pull/9) |
| Working tree | WP07 starter catalog + regression harness |

## Current task

WP07 — StoryPipe starter catalog & regression references (branch `goal/wp07-starter`)

## WP07 — Starter catalog

| Item | Status |
|---|---|
| `motionlib/starter_catalog.py` | DONE |
| `library/starter-catalog.json` (9 entries, 7 priority roles) | DONE |
| Regression harness (`run_starter_regression`) | PASS 9/9 |
| Tests `test_starter_regression.py` | PASS (5) |
| CLI `motionlib catalog starter build\|regression` | DONE |
| Docs | `docs/WP07_STARTER.md` |

Starter roles → motion ids: dialogue `ac148e3890b3`, walk `0f459a56783c`, sit `b8747ff0963c`, stand_up `3da67077ad0e`, point `2dc317d4e1f8`, wave `00000000000a` (pinned), grasp `360702706404`, transition `23d0136d01f4`, collision `0cef1dee9127`.

## WP05 — StoryPipe native integration

| Item | Status |
|---|---|
| Adapter `motionlib/storypipe_adapter.py` | DONE (from WP05 merge) |
| Evidence | `docs/WP05_STORYPIPE.md`, `benchmarks/results/wp05-storypipe/` |

## Progress

- [x] WP01 import normalize (reference strip, ground, calibrated offsets)
- [x] WP03 quality_status + validate-motion joint-jump fix
- [x] WP05 StoryPipe adapter + dual-rig proof
- [x] WP07 starter catalog selection + regression harness
## Quality matrix

| Metric | Status | Value | Target |
|---|---|---:|---:|
| Synth spatial MPJPE | PASS | 6.60 mm | ≤10 |
| Real mono MPJPE | FAIL | **54.27 mm** | ≤50 |
| Real multicam MPJPE | PASS | 21.27 mm | ≤25 |
| Starter regression harness | PASS | 9/9 entries | — |
| Mixamo | SKIPPED | policy | — |
| Meshy | SKIPPED | no free key | — |

## Test results

- Full suite: **105 OK** (3 skipped) after WP07
- Starter regression: package + technical (or pinned golden) on all 9 catalog rows
- Dual-rig retarget monotonic wrist span on retargeting-axis entries

## Errors

9 CMU clips still jump_count=1 (subject 09_*); starter transition clip `23d0136d01f4` is PENDING_VISUAL_APPROVAL

## Blockers

None for WP07 scope

## Next step

Push `goal/wp07-starter`; coordinator handoff

## Limitations (WP07)

- Collision axis uses wrist–torso overlap only (no object mesh penetration GT)
- Walk starter clip lacks `estimated_ground` in index contacts
- Production gates should use `require_quality=TECHNICALLY_VALIDATED` or higher

## Push / sync log

| UTC | Event |
|---|---|
| 2026-12-19T08:28:04Z | WP07 pushed goal/wp07-starter 6d3b523 regression 9/9 |
| 2026-12-19T08:28:00Z | WP07: starter catalog 9 entries, regression 9/9, tests 105 OK |
| 2026-12-19T08:21:15Z | WP01/WP03 pushed goal/wp01-wp03-quality f3046eb |
| 2026-12-19T07:57:30Z | WP05: adapter + dual-rig tests + StoryPipe render R20261219T075534Z-61f9f0 |