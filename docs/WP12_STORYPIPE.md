# WP12 — StoryPipe motion transfer (original scope)

Extends WP05 pose-only Katulu proof to **motion transfer** across starter motion types, with an autonomous **search → select → retarget → shot** path for production agents and the same artifacts for development regression.

Adapter: `motionlib/storypipe_adapter.py` (schema `storypipe.motionlib.adapter/1`, WP12 fields in `provenance`).

## Motion types tested

| Type | Starter role | Evidence |
|---|---|---|
| walk | `walk` | `benchmarks/results/wp12-storypipe/motion_walk.json` |
| sit | `sit` | `motion_sit.json` |
| stand-up | `stand_up` | `motion_stand_up.json` |
| wave | `wave` (pinned golden) | `motion_wave.json` |
| point | `point` | `motion_point.json` |
| dialogue gesture | `dialogue_gesture` | `motion_dialogue_gesture.json` |
| grasp | `grasp` | `motion_grasp.json` |
| motion transitions | `sit` + `stand_up` combine | `motion_motion_transitions.json` |

Matrix summary: `benchmarks/results/wp12-storypipe/motion_matrix.json`.

## Production agent path

1. **Search** — `motionlib storypipe-search "<role>"` or `search_motions()`.
2. **Select** — `select_motion_for_role(role)` reads `library/starter-catalog.json`, else index patterns from `motionlib/starter_catalog.py`.
3. **Rig** — `discover_rig_profiles()` → `pick_compatible_rig_profile()` (20-joint FK + `root_scale`).
4. **Transfer** — `retarget_motion()` projects full `motion.json` onto the rig; clip channel uses `auto_mapping_from_motion()` + `build_clip_from_mapping()` with Katulu pose names from `benchmarks/wp12/katulu_pose_sets.json`.
5. **Shot** — `agent_shot_pipeline()` → `build_clip_event()` for episode_plan v3 inline `keys`.

Sample trace: `benchmarks/results/wp12-storypipe/agent_path.json`.

```bash
python scripts/wp12_storypipe_proof.py --library library --regression
```

## Development regression path

```bash
motionlib catalog starter regression --library library
```

WP12 proof writes `benchmarks/results/wp12-storypipe/starter_regression.json`. Unit tests: `test_wp12_storypipe.py`.

## Incompatible rigs & limits

| Limit | Detail |
|---|---|
| **INCOMPATIBLE_RIG** | All 20 MotionLib joints + valid `root_scale`. Fixture: `rig_profiles/incompatible-partial.json`. |
| **SVG pose names** | Katulu clip keys must exist on `katulu_rig2`. Locomotion approximated via pose quantization. |
| **Full FK vs clip** | Dual-rig retarget on `small-rig` / `tall-rig`; render quality from clip `review`. |
| **Quality gates** | Pinned wave (`00000000000a`) is `needs_review`; use `require_quality` in production. |
| **Transitions** | `combine_motions()` concat only; no blend. |
| **G06 boundary** | No edits to external `storypipe` repo. |

See also `docs/WP05_STORYPIPE.md` and `docs/WP07_STARTER.md`.
