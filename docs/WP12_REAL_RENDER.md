# WP12 — Real StoryPipe motion render (stricter scope)

Prior WP12 (`docs/WP12_STORYPIPE.md`) delivered **approximate pose map** transfer: MotionLib `retarget.clip()` quantizes motion to StoryPipe **named poses** (`neutral`, `explain`, `point_camera`, …). That is **not** per-joint motion; it is a pose-name clip suitable for dialogue blocking only.

This work package adds **FK joint transfer** and **real StoryPipe raster outputs** (PNG frames + MP4).

## Transfer modes (do not conflate)

| Mode | Module / path | What moves | StoryPipe input |
|---|---|---|---|
| **`fk_joint_angles`** (real joint transfer) | `motionlib/storypipe_fk.py` → `motionlib/storypipe_render.py` | MotionLib FK solves 20-joint profile angles; mapped to Katulu modular parts (`upper_arm_*`, `fore_arm_*`, `hand_*`, `pelvis`, …) | Per-frame `timeline[].pose.to = { "spec": { ... } }` |
| **`clip_pose_quantization`** (approximate pose map) | `motionlib/storypipe_adapter.py` → `retarget.clip()` | Nearest named rig pose per keyframe | StoryPipe clip `keys[].pose` names |

IK / foot contact hooks exist as stubs in `storypipe_fk.py` (`apply_optional_ik`); current proof uses FK only. Locomotion legs for walk/run additionally enable StoryPipe `body_walk` on the actor glyph.

## StoryPipe integration (separate repo)

Branch **`integration/motionlib-wp12`** on the StoryPipe repo (does **not** overwrite G06 character work on `fix/g06-honest-motion`).

- Commit: **`91d5228`** — `feat(motionlib): accept inline FK pose specs in compose`
- Change: `src/storypipe/compose.py` — when `pose.to` is `{"spec": {...}}`, use that dict directly instead of blending named poses.

**Before `--render`**, checkout that branch:

```bash
cd ../storypipe && git checkout integration/motionlib-wp12
```

Renders against G06 compose without this patch fail with `unhashable type: 'dict'`.

## Proof command

```bash
python scripts/wp12_real_render_proof.py --library library --render --max-frames 36 --stride 3
```

Katulu library default: `~/storypipe-private/katulu-series-rig2/library`.

## Evidence

| Artifact | Path |
|---|---|
| Matrix + SHAs + limits | `benchmarks/results/wp12-real-render/render_matrix.json` |
| Per-role MP4 | `benchmarks/results/wp12-real-render/<role>/render_fk_joint_transfer.mp4` |
| Frames | `benchmarks/results/wp12-real-render/<role>/frames/frame_*.png` |
| FK sidecar | `benchmarks/results/wp12-real-render/<role>/fk_transfer_sidecar.json` |

### Motion matrix (roles exercised)

| `motion_type` | `transfer_mode` | Notes |
|---|---|---|
| walk | `fk_joint_angles` | `body_walk` on |
| run | `fk_joint_angles` | walk motion + `body_walk` (catalog run proxy) |
| sit | `fk_joint_angles` | |
| stand_up | `fk_joint_angles` | |
| wave | `fk_joint_angles` | high `wrist_span_mean_m` vs neutral |
| point | `fk_joint_angles` | |
| dialogue_gesture | `fk_joint_angles` | |
| grasp | `fk_joint_angles` | |
| motion_transitions | `fk_joint_angles` | sit → stand_up blend + `body_walk` off |

### Verification fields (sidecar / matrix)

Each row includes `fk_joint_transfer` metrics derived from FK world positions:

- **`hip_displacement_m`**, **`hip_y_range_m`** — root trajectory / vertical stability  
- **`min_foot_y_m`** — ground proximity (feet vs floor)  
- **`wrist_span_mean_m`** — hand separation / gesture amplitude  

Compare against `pose_map_approx` on the same row to see how many named poses the clip mapper would have used (`clip_keys`, `poses`).

## Limits (current proof)

- **Frames:** `max_frames=36`, `stride=3` (see matrix `limits`)
- **Rig profile:** `rig_profiles/small-rig.json` (20-joint FK); Katulu glyph is modular, not 1:1 joint count
- **No mono tuning** in this WP
- **Not in scope:** full StoryPipe CLI shot renders with clip-only pose map A/B; IK foot lock; collision mesh tests

## Tests

```bash
python -m unittest test_wp12_storypipe
```