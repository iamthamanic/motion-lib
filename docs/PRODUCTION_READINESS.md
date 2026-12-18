# Production Readiness — Definition of Done matrix

Statuses: **PASS** / **FAIL** / **NOT_TESTED** / **NOT_APPLICABLE** / **SKIPPED** / **PENDING_VISUAL_APPROVAL**.
Brutal honesty: adapter presence ≠ working inference; missing GT ≠ PASS; no threshold gaming.
Updated: 2026-12-18 (MP ensemble weight 0.35 — mono **95.52 mm** still FAIL; multicam PASS).

| Criterion | Status | Evidence / notes |
|---|---|---|
| P0: manifest excludes own checksum | PASS | `file_digests()`; `test_p0_production.ManifestChecksum` |
| P0: acceptance fail-closed | PASS | Missing required → FAIL; `AcceptanceFailClosed` |
| P0: PASS/FAIL/NOT_TESTED/NOT_APPLICABLE | PASS | `motionlib/acceptance.py` + CLI exit 1/2 |
| P0: failed acceptance non-zero exit | PASS | `motionlib acceptance` → 1 (FAIL) / 2 (NOT_TESTED) |
| P0: regression tests | PASS | `python -m unittest discover` → **61 OK** (3 skipped) on 2026-12-18 |
| Community export→import lossless | PASS | Roundtrip of CI asset `5fd9eef8638d`: motion.json SHA identical (`benchmarks/results/community-roundtrip-5fd9eef8638d.json`) |
| Full asset format (canonical JSON) | PASS | `motionlib/asset.py`, `library/assets/<id>/`, reference.json |
| Keyframes auto-extract | PASS (API) | `asset.extract_keyframes`; rights-gated |
| GLB/BVH/preview on demand | PASS | Regenerated on community install from motion.json |
| No raw video in git library | PASS | source scrubbed; `.gitignore` blocks `library/assets/**/source.*` |
| `library/index.json` agent catalog | PASS | **126** assets; `motionlib catalog build` |
| GH Actions validate-motion | PASS | https://github.com/iamthamanic/motion-lib/actions/runs/50363466494 |
| GH Actions test.yml (Ubuntu) | PASS | https://github.com/iamthamanic/motion-lib/actions/runs/50363466448 |
| GH Actions test.yml (macOS) | PASS | https://github.com/iamthamanic/motion-lib/actions/runs/50363466448 |
| GH Actions process-motion | PASS | https://github.com/iamthamanic/motion-lib/actions/runs/50332288419 — asset `5fd9eef8638d`, no source video |
| GH Actions publish-motion | PASS | https://github.com/iamthamanic/motion-lib/actions/runs/50334583862 — published/idempotent `5fd9eef8638d` from process run 50332288419 |
| Real video automated ingest | PASS | `golden/wave-input.mp4` → library assets (fast/planar + CI quality) |
| Re-download + lossless re-import | PASS | community pack/install of `5fd9eef8638d` motion.json identical |
| StoryPipe fragment (real channels) | PASS | Bundle export → `benchmarks/results/storypipe-katulu-bundle/` |
| StoryPipe full project validate | PASS | `storypipe validate episodes/001r4.plan.json --project katulu-series` → ok |
| Katulu end render (technical) | PASS | preflight `render_ready=true`; preview/render OK → `benchmarks/results/storypipe-katulu/render_candidate.mp4` (run `R20261218T183927Z-2ab537`); see `HUMAN_APPROVAL_PENDING.md` |
| Katulu visual sign-off | PENDING_VISUAL_APPROVAL | Technical render succeeded; human visual approval of refs vs animation still required |
| Synth 3D MPJPE ≤10 mm | PASS | **6.60 mm** mean (spatial/quality) on `golden/wave-input.mp4` vs `library/assets/00000000000a` (ensemble gated off when planar) |
| Real mono ≤50 mm | FAIL | **95.52 mm** default mean (`benchmarks/results/real-benchmark-2026-12-18-mp035.json`) — MP weight 0.35 + MixSTE/MB-81; PA floor ≈76 mm; thresholds unchanged |
| Real multicam ≤25 mm | PASS | Combined mean **21.27 mm** (same JSON) |
| Hand-object contact ≤2 mm | PASS | g02cd measured medicine bottle: min distal gap **0.019 mm**; report `benchmarks/results/contact-medicine-bottle.json` |
| Penetration ≤1 mm | PASS | g02cd `all_hand_max_penetration_mm` **0.446 mm** (≤1); same report |
| Benchmark ≥100 lawful sequences | PASS | **126** publishable CMU-MOCAP BVH assets in `library/` |
| RTMW3D ONNX inference | PASS (experimental path) | RTMPose-M ONNX used in spatial 2D refine + multiview refine on M4 Pro; not a quality PASS for mono/multicam targets |
| CoreML convert | SKIPPED | `coremltools.converters.onnx` removed in current coremltools — cannot convert on this machine |
| Mixamo import | SKIPPED | Policy: no Mixamo (registration / ToS) |
| Meshy API import | SKIPPED | No `MESHY_API_KEY` in env/Keychain/GH; paid API out of scope |
| Ollama Cloud tagging | SKIPPED | No `OLLAMA_API_KEY`; local/rule-based tagging remains |

## Quality targets (do not loosen)

See `motionlib/acceptance.py` TARGETS and `VERIFICATION.md`. New measurement runs must use `real_benchmark.py` / `compare-models` — never invent PASS rows.

### Latest measurements (2026-12-18 night, Apple M4 Pro)

| Metric | Value | Target | Status |
|---|---:|---:|---|
| Synth spatial MPJPE | 6.60 mm | ≤10 | PASS |
| Real mono (default) | 95.52 mm | ≤50 | FAIL |
| Real multicam | 21.27 mm | ≤25 | PASS |
| Hand contact (g02cd) | 0.019 mm | ≤2 | PASS |
| Penetration (g02cd) | 0.446 mm | ≤1 | PASS |
| Library lawful count | 126 | ≥100 | PASS |

### What improved vs prior FAIL numbers

| Metric | Before | After | Notes |
|---|---:|---:|---|
| Real mono | 171.78 → 127.45 → 98.04 → 95.86 mm | **95.52 mm** | MixSTE+MB-81 + MP weight 0.35 (offline sweep) |
| Real multicam | 57.68 → 31.08 mm | **21.27 mm** | COCO DLT + calibrated offsets + exact spine basis (held) |
| Synth spatial | 8.10 → 7.85 mm | **6.60 mm** | Still ≤10; lifter ensemble gated off when planar |

**Remaining blocker:** real mono ≤50 mm is **honest FAIL** — not loosened. Exhaustive free tooling (MediaPipe Heavy, RTMW3D-x, MotionBERT 27/81/243, MixSTE-243, Depth-Anything, geometric bone/ray lifts, PnP, multi-ensembles, weight sweeps) bottoms out at ~95.5 mm hip-relative / ~76 mm PA-MPJPE vs Pose2Sim leave-one-out DLT (`VERIFICATION.md` protocol: hip-relative, no Procrustes). Closing the gap needs multi-view at ingest or a stronger registered/paid 3D model. Latest: `benchmarks/results/real-benchmark-2026-12-18-mp035.json`; prior floor notes in `real-benchmark-2026-12-18-mixste-ensemble.json`.

## Example assets

- `library/assets/00000000000a` — seeded golden wave demo
- `library/assets/3bd5bb81adca` — automated ingest of `golden/wave-input.mp4` (no source video)
- `library/assets/5fd9eef8638d` — CI process-motion quality ingest (run 50332288419)
- `library/assets/*` — CMU mocap imports (CMU-MOCAP license)

## StoryPipe / Katulu

Technical path (completed 2026-12-18):

1. Registered `three_quarter_left` + poses (`hands_on_hips`, `fist_pump`, `thumbs_up`, `hold_chest`) + labcoat tql layers in katulu-series library manifest (local StoryPipe project under `Downloads/storypipe/katulu-series` — not this git repo).
2. `storypipe assets index` → 79902 assets.
3. `preflight` → `render_ready=true`.
4. `preview` → storyboard PNG.
5. `render` → `benchmarks/results/storypipe-katulu/render_candidate.mp4`.

**PENDING_VISUAL_APPROVAL** for artistic sign-off only — does not block technical release.

## External blockers (non-release-blocking)

| Item | Status | Reason |
|---|---|---|
| Mixamo | SKIPPED | Explicit policy skip |
| Meshy | SKIPPED | No free key; paid |
| Ollama Cloud | SKIPPED | No key |
| CoreML | SKIPPED | Converter API gone |
| Real mono ≤50 | FAIL | Measured 95.52 mm; free-tooling PA floor ~76 mm; thresholds unchanged |
| Real multicam ≤25 | PASS | Measured 21.27 mm |

## Open PRs

- #5 production-readiness — **MERGED** 2026-12-18 (`2ac14fd`)
- #9 motion-library-bootstrap — open (`feature/motion-library-bootstrap`)
