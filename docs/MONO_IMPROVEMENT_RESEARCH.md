# Mono improvement research (G5)

**Package:** Goal G5 — research + documentation only  
**Authoring UTC:** 2026-12-20T12:08:00Z  
**Branch:** `feature/motion-library-bootstrap`  
**Does not block:** Motion Library readiness (catalog / Studio / agent paths)  
**Does block:** Full WP08 video-recognition production approval (`motionlib/video_recognition.py`)

Hard policy (binding):

- Do **not** loosen `real_mono_mpjpe_mm` (50), multicam (25), or synth (10) in `motionlib/acceptance.py` TARGETS.
- Mixamo / Meshy stay **SKIPPED**.
- Do **not** claim mono **PASS** or full video-recognition approval while measured mono &gt; 50 mm.
- Library-ready path ≠ recognition approved.

---

## 1. Current honest evidence

### 1.1 Thresholds (unchanged)

| Metric | Target | Source |
|---|---:|---|
| Synth spatial MPJPE | ≤10 mm | `TARGETS["synthetic_3d_mpjpe_mm"]` in `motionlib/acceptance.py` |
| Real mono MPJPE | ≤50 mm | `TARGETS["real_mono_mpjpe_mm"]` |
| Real multicam MPJPE | ≤25 mm | `TARGETS["real_multicam_mpjpe_mm"]` |

### 1.2 Best measured stack (hunt tip)

| Metric | Value | Target | Status | Evidence |
|---|---:|---:|---|---|
| Real mono (`default.average_mm`) | **53.127 mm** | ≤50 | **FAIL** (~3.13 mm short) | `benchmarks/results/real-benchmark-2026-12-20-kn80.json` |
| Real multicam (`default.combined.mean_mm`) | **21.274 mm** | ≤25 | **PASS** | same JSON |
| Synth spatial | **6.60 mm** | ≤10 | **PASS** | prior / readiness matrix |

Per-camera mono means in that run (Pose2Sim cams 1–4):

| Cam index | mean_mm |
|---:|---:|
| 0 | 59.40 |
| 1 | 48.63 |
| 2 | 47.59 |
| 3 | 56.90 |

Cams 0 and 3 dominate the remaining gap; cams 1–2 already sit under 50 mm individually.

### 1.3 WP08 secured snapshot (gate pin)

| Metric | Value | Notes |
|---|---:|---|
| Mono | **53.80 mm** | Pinned in `motionlib/video_recognition.py` `_MEASURED` + `docs/WP08_VIDEO_RECOGNITION.md` |
| Evidence | `benchmarks/results/real-benchmark-2026-12-19-wp08-verify.json` | Knee/shoulder Z amplify **off** (production defaults) |

**Honesty rule:** Report both numbers. Hunt-best **53.127** proves incremental soft-IK / tip / MAG progress under the kn80 feature pin set; WP08 **53.80** is the secured production-default re-verify. Neither is PASS. Studio banner uses **53.127 FAIL** (`motionlib/index.html` `#recognition-banner`).

### 1.4 Known PARTIAL behavior

`evaluate_video_recognition()` returns **PARTIAL** when synth + multicam PASS and mono FAIL:

- `full_video_recognition_approval=False`
- `motion_library_ingest=PASS` (unblocked)
- `storypipe_binding=PASS` (unblocked)

So agents and Studio may ship the **library** while recognition remains explicitly not approved. See `docs/PRODUCTION_READINESS.md`, `docs/GOAL_COMPLETION_AUDIT.md`, `docs/MOTIONLIB_READY_PLAN.md` §1.3 / acceptance §4 item 5.

---

## 2. In-repo levers that could close ~3 mm (no threshold change)

Ranked by estimated chance to shave millimetres on the **Pose2Sim hold-out** without inventing PASS. Risk = regression to multicam / synth / generalization / code complexity.

| Rank | Lever | Where | Est. upside | Risk | Status / evidence |
|---:|---|---|---|---|---|
| 1 | **Per-cam tip / soft-IK micro-tune (cam0/cam3 only)** | `motionlib/capture.py` soft-IK (`pose2sim_soft_ik_*`, tip mid/forearm/shank/thigh alphas); kn80 pin in `real_benchmark.py` | Low–medium (~0.5–2 mm if lucky) | Medium — overfit to 4 cams; many micro-probes already flat at 53.127 | STATE log 2026-12-20: dozens of tip/kn/MAG restores; best held |
| 2 | **Temporal filter / tip EMA / wrist smooth σ** | `temporal_stabilize` (`modes.py` quality/production); `motionbert_smooth_sigma`; `pose2sim_tip_ema` (+ sigma) in `capture.py` | Low | Medium–high — tip EMA rejected (`99ff97c9`, `real-benchmark-2026-12-20-tipema.rejected.json`); σ sweeps historically flat or WORSE | Prefer **measured** ablations only |
| 3 | **Backend / 2D detector choice** | `modes.py` backends; RTMPose-M vs L/X; MediaPipe compare; `compare-models` CLI | Low on this hold-out | High — RTMPose-X / YOLO / DWPose rejected (STATE: RTMPose-X destroys mono; YOLO ~212 mm) | Keep RTMPose-M spatial path; do not swap default without full bench |
| 4 | **Ensemble weight / MixSTE / VideoPose / FT-H36M** | `capture.py` MotionBERT ensemble, MAG ankle/wrist limb_dir, FT weights | Low residual | Medium — MixSTE mix alone often WORSE; VP/MAG+TT historically regressed hard | Stack already heavily tuned; oracle wrists ~39 mm (WP08 doc) implies **joint-local** headroom, not free global ensemble gain |
| 5 | **Calibration / bone scale / residual heads** | `calibrate_offsets`, bone_scale, Trial_2 Ridge/MLP residuals, Z amplify | Low | High — T1==SP contamination invalidated early wins; domain-gap residuals hurt SP | Stick to Trial_2-only / LOO-honest recipes; never train on eval cams |
| 6 | **Foot-ground IK relation** | `modes.py` `foot_ground_ik=True` for Quality; bench pin `False` in `real_benchmark.py`; `docs/FOOT_GROUND_IK.md` | **None for MPJPE** | High for mono bench — STATE: foot IK polluted mono ~56 mm (`2026-12-20T00:20:26Z`) | Foot IK improves **playback contact**, not MPJPE gate. Keep **off** on mono hunt / `real_benchmark` |
| 7 | **Multicam vs mono path** | Combined DLT path already **21.27 PASS** | N/A for mono gate | — | Multicam success does **not** transfer; mono is single-view depth ambiguity |
| 8 | **Data quality (2D GT / cache integrity)** | Pose2Sim demo cams; SHA256 restore incidents in STATE | Hygiene only | Medium if caches corrupt | Re-validate video digests before claiming a new best |
| 9 | **Knee/shoulder Z amplify (opt-in)** | Features `pose2sim_knee_z_amplify`, `pose2sim_shoulder_z_amplify` | Uncertain | Medium — WP08 left **off** until full sign-off; kn80 hunt may enable knee path | Any enablement needs **full** `real_benchmark` + secured-default comparison |

### Existing hooks (pointers only — no rewrite in G5)

```text
motionlib/acceptance.py          # TARGETS — do not edit for “PASS”
motionlib/video_recognition.py   # PARTIAL gate; pinned 53.80 snapshot
motionlib/capture.py             # ensemble, soft-IK, tip EMA, temporal smooth
motionlib/modes.py               # quality/production: temporal_stabilize + foot_ground_ik
motionlib/core.py                # foot_ground_ik post-process
real_benchmark.py                # kn80-style feature pins; foot_ground_ik=False
docs/WP08_VIDEO_RECOGNITION.md   # PARTIAL narrative + independent smokes
docs/FOOT_GROUND_IK.md           # contact quality ≠ mono MPJPE
docs/PRODUCTION_READINESS.md     # DoD matrix
```

---

## 3. What NOT to do

| Anti-pattern | Why |
|---|---|
| Raise mono target above 50 mm (or “temporary” 53) | Manufactures PASS; violates `docs/GIT_PERSISTENCE.md` / Goal policy |
| Claim Studio / library “recognition approved” | Banner and gate say otherwise |
| Enable Mixamo / Meshy to “improve” numbers | Policy SKIPPED; not mono evidence |
| Train residuals on Pose2Sim eval sequences / Trial_1≡SP | Invalidates honesty (historical CRITICAL in STATE) |
| Turn on foot-ground IK during mono MPJPE hunt | Measured pollution (~56 mm) |
| Large experimental pipeline rewrite in a library-ready Goal | Out of scope for G5; separate WP |
| Cherry-pick only cams 1–2 average | Gate is **four-cam average**; gaming reporting |
| Silence Studio banner or pin an older better number without JSON | Honesty failure |

---

## 4. Recommended next experiments (future WP — not G5 exit)

Ordered for a dedicated mono WP after library Goal completes:

1. **Cam0/cam3 error atlas** — joint-wise MPJPE from kn80 artifacts; confirm whether wrists/ankles/depth still dominate (oracle ~39 mm suggests wrists).
2. **Frozen kn80 baseline + single-knob A/B** — one feature change per full `real_benchmark.py --download`; reject if multicam drifts or mono ≥ 53.127.
3. **Secured-default re-verify** — after any candidate &lt;50, re-run with WP08 defaults (knee/sho Zamp off) and update `video_recognition._MEASURED` only with that JSON.
4. **Independent smoke set** — `benchmarks/runners/run_wp08_independent.py` / `wp08-independent-videos.json` must not regress ingest.
5. **Optional:** leave foot IK on for Studio Quality playback; keep off for gate benches (already documented).

Exit for a future mono WP: measured `default.average_mm` ≤ 50 **and** multicam ≤ 25 **and** synth ≤ 10, thresholds untouched, Mixamo/Meshy still SKIPPED unless policy changes.

---

## 5. Library vs recognition (Studio / STATE honesty)

| Claim | Allowed now? |
|---|---|
| Catalog v2 ~3716 / Studio browse / agent `--dev` search | Yes (library purpose) |
| Synth + multicam PASS | Yes (measured) |
| Mono FAIL 53.127 (hunt) / 53.80 (WP08 pin) | Must state |
| WP08 **PARTIAL** | Must state |
| Full video-recognition production approval | **No** |
| Mono PASS | **No** |

G5 completion = this document + STATE / plan updates. Closing the 3 mm gap is **explicitly non-blocking** for library-purpose Goal readiness (`MOTIONLIB_READY_PLAN` P2.1).

---

## 6. Traceability

| Artifact | Path |
|---|---|
| This research | `docs/MONO_IMPROVEMENT_RESEARCH.md` |
| Hunt best JSON | `benchmarks/results/real-benchmark-2026-12-20-kn80.json` |
| WP08 verify JSON | `benchmarks/results/real-benchmark-2026-12-19-wp08-verify.json` |
| Gate code | `motionlib/video_recognition.py` |
| Thresholds | `motionlib/acceptance.py` |
| Studio banner | `motionlib/index.html` (`#recognition-banner`) |
| Live state | `STATE.md` |
| Ready plan | `docs/MOTIONLIB_READY_PLAN.md` |
