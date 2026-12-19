# WP08 — Video recognition (finish / secure)

**Overall: PARTIAL** (2026-12-19). Thresholds in `motionlib/acceptance.py` unchanged.

Mono optimization loops are **stopped** for Final Production Release. Artifacts on **`archive/wp08-mono-partial`** only — see [`WP08_MONO_ARCHIVE.md`](WP08_MONO_ARCHIVE.md); **do not merge** to RC.

## Measured vs targets (calibrated Pose2Sim hold-out)

| Metric | Measured | Target | Status |
|---:|---:|---:|---|
| Synth spatial MPJPE | 6.60 mm | ≤10 | PASS |
| Real mono MPJPE | **53.80 mm** | ≤50 | FAIL |
| Real multicam MPJPE | 21.27 mm | ≤25 | PASS |

Evidence: `benchmarks/results/real-benchmark-2026-12-19-wp08-verify.json` (WP08 re-verify; knee/shoulder Zamp off). Prior elz run: `real-benchmark-2026-12-19-elz.json` (54.14 mm).

Re-verify: `python real_benchmark.py --download` → compare `default.average_mm` and `default.combined.mean_mm`.

## Gating (`motionlib/video_recognition.py`)

| Capability | Status |
|---|---|
| Full video-recognition approval | **No** (mono FAIL) |
| Motion library ingest / catalog | **Yes** |
| StoryPipe binding / Katulu technical path | **Yes** |
| Mixamo / Meshy import | SKIPPED (policy) |

Do **not** claim full video-recognition release while mono remains above 50 mm.

## Secured defaults (WP08)

Production ingest uses the validated stack:

- Wrist / ankle / elbow per-cam Z amplify (elz configuration) — **on** by default.
- Knee / shoulder Z amplify — **off** by default (proxy-only; no full benchmark sign-off).

Opt in via ingest features: `pose2sim_knee_z_amplify`, `pose2sim_shoulder_z_amplify`.

## Independent videos (no training / tuning data)

Scripts and clips **not** used for Trial\_2 residual training or parameter sweeps:

| Clip | Source | Role |
|---|---|---|
| Pose2Sim `cam01–04.mp4` | Perfanalytics demo | Calibrated mono/multicam benchmark |
| `golden/wave-input.mp4` | Local golden | Synth MPJPE + ingest smoke |
| NTU RGB skeleton clip | MMAction2 sample | Ingest smoke (`verify_real.py`) |
| OpenPose example street | CMU-Perceptual-Computing-Lab | Multi-person ingest smoke |

Run smoke: `python verify_real.py --download`  
Compare backends: `python -m motionlib compare-models golden/wave-input.mp4`

Results artifact: `benchmarks/results/wp08-independent-videos.json` (from `benchmarks/runners/run_wp08_independent.py`).

## Attempts exhausted on mono (free tooling)

Best **gated** full-ingest mono: **53.80 mm** WP08 secured defaults (not ≤50; prior elz **54.14 mm**). Many post-processing and ensemble variants rejected or regressed; see `docs/CHANGELOG.md`. Oracle wrist stack ≈39 mm suggests residual headroom but not achieved end-to-end with current weights.

## CLI

```bash
python -c "import json; from motionlib.video_recognition import evaluate_video_recognition as e; print(json.dumps(e(), indent=2))"
```