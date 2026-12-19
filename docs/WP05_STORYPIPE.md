# WP05 — Native StoryPipe integration

Motion-Lib adapter: `motionlib/storypipe_adapter.py` (schema `storypipe.motionlib.adapter/1`).

## Capabilities

| Capability | API / CLI |
|---|---|
| Search motions | `motionlib storypipe-search "query"` or `search_motions()` |
| Load + checksum + version pin | `load_motion(id, version=…)` |
| Quality gate | `StoryPipeAdapterError` on `rejected` / optional `require_quality` |
| Retarget (≥2 rig profiles) | `retarget_motion()`, `dual_rig_retarget_report()` — profiles in `rig_profiles/` |
| Time adapt | `resample_motion()` |
| Mirror | `mirror_motion()` |
| Combine | `combine_motions()` |
| StoryPipe clip shot | `build_clip_from_mapping()` → inline `clip` keys (episode_plan v3) |
| Incompatible rig | `assess_rig_profile()` → `INCOMPATIBLE_RIG` |

CLI: `motionlib storypipe-shot ID actor line mapping.json` emits an injectable benchmark plan fragment.

## StoryPipe engine

Uses real StoryPipe 0.8.1 director behaviour: `clip` events with authored `keys` (no rig `clips` entry required). Does **not** patch the `storypipe` repo (G06-safe).

Proof driver: `scripts/wp05_storypipe_proof.py`.

## Evidence (2026-12-19)

| Artifact | Path |
|---|---|
| Dual-rig retarget | `benchmarks/results/wp05-storypipe/dual_rig_retarget.json` |
| Episode plan | `benchmarks/results/wp05-storypipe/WP05_MOTIONLIB.plan.json` |
| Render summary | `benchmarks/results/wp05-storypipe/render.json` |
| Render log (motion id / version / rig) | `benchmarks/results/wp05-storypipe/motionlib_render_log.json` |
| Preview MP4 | `benchmarks/results/wp05-storypipe/render_candidate.mp4` |
| Resolved timeline (clip channel) | `benchmarks/results/wp05-storypipe/run_timeline.json` |

StoryPipe run: `R20261219T075534Z-61f9f0` on `katulu-series` (local project under Downloads).

## Limitations

- Clip pose names must exist on the target SVG rig (`wave-katulu-map.json` maps to `neutral` / `explain` / `point_camera` for `katulu_rig2`).
- Full `render` needs StoryPipe extras (`storypipe[align,voice]`) and local `katulu-series` project.
- Motion quality `needs_review` does not block technical proof; set `require_quality` for production gates.