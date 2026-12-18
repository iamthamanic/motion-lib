# MotionLib — agent state (live)

> Agents must update this file at least every **15 minutes** while working, and after every completed work package. Timestamps are **UTC**. See [`docs/GIT_PERSISTENCE.md`](docs/GIT_PERSISTENCE.md).

## Snapshot

| Field | Value |
|---|---|
| Updated (UTC) | 2026-12-18T23:43:36Z |
| Branch | `feature/motion-library-bootstrap` |
| HEAD | `237c1a5e417ed4ccaf9a92594cf100b74028a0dd` |
| PR | [#9](https://github.com/iamthamanic/motion-lib/pull/9) |
| Working tree | clean (pre-persistence commit) |

## Current task

Mono: applied MP weight default 0.45→0.35 from offline sweep (−0.4 mm proxy); full real_benchmark running to verify.
## Progress

- [x] Persistence protocol pushed (be8d0fa)
- [x] Offline ensemble weight sweep
- [x] Default motionbert_mp_weight 0.35
- [ ] Full real_benchmark verification
- [ ] Update PRODUCTION_READINESS if improved
## Quality matrix (verified from repo docs + benchmark JSON)

| Metric | Status | Value | Target |
|---|---|---:|---:|
| Synth spatial MPJPE | PASS | 6.60 mm | ≤10 |
| Real mono MPJPE | FAIL | 95.86 mm | ≤50 |
| Real multicam MPJPE | PASS | 21.27 mm | ≤25 |
| Katulu technical render | PASS | `render_candidate.mp4` | — |
| Katulu visual sign-off | PENDING_VISUAL_APPROVAL | human approval | — |
| Mixamo | SKIPPED | policy | — |
| Meshy | SKIPPED | no free key | — |

Evidence: `docs/PRODUCTION_READINESS.md`, `benchmarks/results/real-benchmark-2026-12-18-mixste-ensemble.json`.

## Test results

- Latest real benchmark (2026-12-18 night, M4 Pro): synth PASS / mono FAIL 95.86 / multicam PASS 21.27
- Unit tests last recorded green in production matrix: `python -m unittest discover` → 61 OK (3 skipped)
- Thresholds unchanged (`real_mono_mpjpe_mm` = 50)

## Errors

None. Offline proxy avg 97.99 vs baseline 98.40 (not FK-pipeline 95.86).
## Blockers

Real mono ≤50 still structurally blocked (PA floor ~76 mm). Mixamo/Meshy SKIPPED.
## Next step

Complete real_benchmark; record mono mean; WIP commit results; do not loosen ≤50 mm.
## Push / sync log

| UTC | Event |
|---|---|
| 2026-12-18T23:43:36Z | sweep done best w_mp=0.35 delta≈-0.4mm; starting full real_benchmark |
| 2026-12-18T23:40:02Z | starting offline mono weight sweep |
| 2026-12-18T23:39:43Z | persistence push OK be8d0fa; mono iteration started |
| 2026-12-18T23:39:39Z | staging persistence commit |
| 2026-12-18T23:39:34Z | pre-commit persistence bootstrap |
| 2026-12-18T23:39:17Z | STATE.md created; branch synced; HEAD verified `387cde4` |
