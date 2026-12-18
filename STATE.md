# MotionLib — agent state (live)

> Agents must update this file at least every **15 minutes** while working, and after every completed work package. Timestamps are **UTC**. See [`docs/GIT_PERSISTENCE.md`](docs/GIT_PERSISTENCE.md).

## Snapshot

| Field | Value |
|---|---|
| Updated (UTC) | 2026-12-18T23:39:39Z |
| Branch | `feature/motion-library-bootstrap` |
| HEAD | `387cde453619fa2b91f3756647c2ebbbb0f06382` |
| PR | [#9](https://github.com/iamthamanic/motion-lib/pull/9) |
| Working tree | clean (pre-persistence commit) |

## Current task

Persistence docs committed; starting mono FAIL next iteration under WIP cadence (thresholds unchanged).
## Progress

- [x] Pull/rebase feature branch
- [x] STATE.md + docs/GIT_PERSISTENCE.md + scripts/update_state.py + .cursor rule
- [x] AgentShield Grade A on .cursor
- [ ] Push persistence commit
- [ ] Mono next free-tooling iteration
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

- None in this session (persistence bootstrap).

## Blockers

- **Real mono ≤50 mm:** free ONNX / MediaPipe / geometric stack bottoms out ~95.86 mm hip-relative (PA floor ~76 mm) vs Pose2Sim LOO DLT. Closing gap likely needs multi-view at ingest or registered/paid 3D model. Do **not** loosen threshold. Do **not** use Mixamo/Meshy.

## Next step

Probe remaining free mono levers (temporal/per-cam weights); WIP commit + STATE every ≤15 min; re-benchmark if code changes.
## Push / sync log

| UTC | Event |
|---|---|
| 2026-12-18T23:39:39Z | staging persistence commit |
| 2026-12-18T23:39:34Z | pre-commit persistence bootstrap |
| 2026-12-18T23:39:17Z | STATE.md created; branch synced; HEAD verified `387cde4` |
