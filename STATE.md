# MotionLib — agent state (live)

> Agents must update this file at least every **15 minutes** while working, and after every completed work package. Timestamps are **UTC**. See [`docs/GIT_PERSISTENCE.md`](docs/GIT_PERSISTENCE.md).

## Snapshot

| Field | Value |
|---|---|
| Updated (UTC) | 2026-12-18T23:50:00Z |
| Branch | `feature/motion-library-bootstrap` |
| HEAD | `a3cd1c94f7bdf77e2d5d93846af855bead7b5a16` |
| PR | [#9](https://github.com/iamthamanic/motion-lib/pull/9) |
| Working tree | WIP mono: MotionAGFormer download + multi-lifter sweep |

## Current task

Cut real mono MPJPE from 95.52 mm toward ≤50 mm with free tools. Trying MotionAGFormer-243/27 ONNX + MixSTE+MB81+MB243 multi-ensemble + axis/joint sweeps. Thresholds unchanged.

## Progress

- [x] Resume from STATE (mono 95.52 FAIL; multicam 21.27 PASS)
- [x] Identified unused local MB-243 + new HF MotionAGFormer-3d-ONNX
- [ ] Download MotionAGFormer ONNX
- [ ] Offline multi-lifter / axis / per-joint sweep
- [ ] Wire best free lever into capture + full real_benchmark
- [ ] Keep multicam/synth green; docs/STATE cadence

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

- Prior: real_benchmark default avg **95.5158 mm**; multicam **21.2737 mm**
- Thresholds unchanged (`real_mono_mpjpe_mm` = 50)

## Errors

- None blocking.

## Blockers

- **Real mono ≤50 mm:** free stack ~95.5 mm hip-relative (PA floor ~76 mm). Weight tuning alone is sub-mm. Exploring MotionAGFormer + triple/quad ensembles. Do **not** loosen threshold.

## Next step

Finish MotionAGFormer download; run offline multi-lifter sweep; implement winner; rebench.

## Push / sync log

| UTC | Event |
|---|---|
| 2026-12-18T23:50:00Z | WIP resume: MotionAGFormer + multi-lifter mono attack |
| 2026-12-18T23:47:37Z | results commit 960e68e pushed; mono 95.52 FAIL held threshold |
| 2026-12-18T23:39:17Z | STATE.md created; HEAD verified `387cde4` |
| 2026-12-18T23:39:39Z | Persistence commit `be8d0fa` pushed |
| 2026-12-18T23:39:43Z | WIP STATE mono start `ae4971f` |
| 2026-12-18T23:40:02Z | WIP STATE sweep start `237c1a5` |
| 2026-12-18T23:43:36Z | WIP MP weight 0.35 + sweep `9d3ae5c` |
| 2026-12-18T23:43:58Z | WIP real_benchmark running `db8c89f` |
| 2026-12-18T23:47:27Z | Benchmark done: mono 95.52 FAIL; multicam 21.27 PASS; documenting |
