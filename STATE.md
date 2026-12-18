# MotionLib — agent state (live)

> Agents must update this file at least every **15 minutes** while working, and after every completed work package. Timestamps are **UTC**. See [`docs/GIT_PERSISTENCE.md`](docs/GIT_PERSISTENCE.md).

## Snapshot

| Field | Value |
|---|---|
| Updated (UTC) | 2026-12-18T23:47:27Z |
| Branch | `feature/motion-library-bootstrap` |
| HEAD | (updating in this commit) |
| PR | [#9](https://github.com/iamthamanic/motion-lib/pull/9) |
| Working tree | committing mono + persistence results |

## Current task

Completed: git persistence protocol + mono ensemble weight iteration (MP 0.35 → **95.52 mm** FAIL). Ready for autonomous resume.

## Progress

- [x] Pull/rebase feature branch (up to date at `387cde4`)
- [x] `STATE.md` + `docs/GIT_PERSISTENCE.md` + `scripts/update_state.py` + `.cursor/rules/git-persistence.mdc`
- [x] Persistence commit `be8d0fa` pushed
- [x] Offline ensemble weight sweep
- [x] Default `motionbert_mp_weight` 0.45→0.35
- [x] Full `real_benchmark` verification
- [x] Update PRODUCTION_READINESS / CHANGELOG

## Quality matrix

| Metric | Status | Value | Target |
|---|---|---:|---:|
| Synth spatial MPJPE | PASS | 6.60 mm (prior; ensemble gated on planar) | ≤10 |
| Real mono MPJPE | FAIL | **95.52 mm** | ≤50 |
| Real multicam MPJPE | PASS | 21.27 mm | ≤25 |
| Katulu technical render | PASS | `render_candidate.mp4` | — |
| Katulu visual sign-off | PENDING_VISUAL_APPROVAL | human approval | — |
| Mixamo | SKIPPED | policy | — |
| Meshy | SKIPPED | no free key | — |

Evidence: `benchmarks/results/real-benchmark-2026-12-18-mp035.json`.

## Test results

- `unittest test_motionbert_lift`: 4 OK
- real_benchmark (M4 Pro): default avg **95.5158 mm**; combined multicam **21.2737 mm**
- Delta vs prior MixSTE ensemble (95.86): **−0.34 mm** mono
- Thresholds unchanged (`real_mono_mpjpe_mm` = 50)

## Errors

- None blocking.

## Blockers

- **Real mono ≤50 mm:** free stack ~95.5 mm hip-relative (PA floor ~76 mm). Weight tuning is sub-mm only. Need multi-view at ingest or registered/paid 3D model. Do **not** loosen threshold. Mixamo/Meshy SKIPPED.

## Next step

1. Further mono work only if a new free lever appears (not micro weight tuning).
2. Katulu remains PENDING_VISUAL_APPROVAL (human).
3. Keep 15-min STATE/commit cadence on any new work.

## Push / sync log

| UTC | Event |
|---|---|
| 2026-12-18T23:39:17Z | STATE.md created; HEAD verified `387cde4` |
| 2026-12-18T23:39:39Z | Persistence commit `be8d0fa` pushed |
| 2026-12-18T23:39:43Z | WIP STATE mono start `ae4971f` |
| 2026-12-18T23:40:02Z | WIP STATE sweep start `237c1a5` |
| 2026-12-18T23:43:36Z | WIP MP weight 0.35 + sweep `9d3ae5c` |
| 2026-12-18T23:43:58Z | WIP real_benchmark running `db8c89f` |
| 2026-12-18T23:47:27Z | Benchmark done: mono 95.52 FAIL; multicam 21.27 PASS; documenting |
