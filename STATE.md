# MotionLib — agent state (live)

> Agents must update this file at least every **15 minutes** while working, and after every completed work package. Timestamps are **UTC**. See [`docs/GIT_PERSISTENCE.md`](docs/GIT_PERSISTENCE.md).

## Snapshot

| Field | Value |
|---|---|
| Updated (UTC) | 2026-12-19T00:06:29Z |
| Branch | `feature/motion-library-bootstrap` |
| HEAD | `1fb9168bd166d4755a7819119f0df3d811bf9f0f` |
| PR | [#9](https://github.com/iamthamanic/motion-lib/pull/9) |
| Working tree | WIP mono: MotionAGFormer download + multi-lifter sweep |

## Current task

mono: STCFormer no gain; shipping ensemble smooth σ=2; full rebench
## Progress

- [x] MAG+TT regressed to 127.17 — defaults off
- [x] Ablation cache: best smoothσ2 ≈95.94 proxy
- [x] Depth-Anything / geometric / STCFormer — no gain or worse
- [x] Ship motionbert_smooth_sigma=2.0 after ensemble
- [ ] Full real_benchmark with smooth σ=2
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

**Real mono ≤50:** free-lifter oracle ~95 mm; PA floor ~68. Smooth σ=2 best tiny gain. Do not loosen threshold.
## Next step

record smoothσ2 real_benchmark; keep searching free levers
## Push / sync log

| UTC | Event |
|---|---|
| 2026-12-19T00:06:29Z | STCFormer avg 117 alone / 98.4 ens; smoothσ2 proxy 95.94; DA/MAG/TT/geo hurt |
| 2026-12-19T00:01:06Z | heartbeat: ablation lift cache cam4 in progress |
| 2026-12-18T23:57:00Z | MAG+TT mono 127.17 FAIL regression; multicam 21.27 held; defaults reverted |
| 2026-12-18T23:56:05Z | heartbeat: real_benchmark MAG+TT still running |
| 2026-12-18T23:52:27Z | WIP: starting full real_benchmark MAG+TT |
| 2026-12-18T23:52:19Z | WIP: TT 2D refine default on; MAG via motionbert_mag |
| 2026-12-18T23:51:09Z | WIP: MAG+batch lift+hypothesis; sweep PID active |
| 2026-12-18T23:50:00Z | WIP resume: MotionAGFormer + multi-lifter mono attack |
| 2026-12-18T23:47:37Z | results commit 960e68e pushed; mono 95.52 FAIL held threshold |
| 2026-12-18T23:39:17Z | STATE.md created; HEAD verified `387cde4` |
| 2026-12-18T23:39:39Z | Persistence commit `be8d0fa` pushed |
| 2026-12-18T23:39:43Z | WIP STATE mono start `ae4971f` |
| 2026-12-18T23:40:02Z | WIP STATE sweep start `237c1a5` |
| 2026-12-18T23:43:36Z | WIP MP weight 0.35 + sweep `9d3ae5c` |
| 2026-12-18T23:43:58Z | WIP real_benchmark running `db8c89f` |
| 2026-12-18T23:47:27Z | Benchmark done: mono 95.52 FAIL; multicam 21.27 PASS; documenting |
