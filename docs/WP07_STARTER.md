# WP07 — StoryPipe starter catalog & regression references

Production-oriented motion picks for StoryPipe agents, plus a reproducible harness for IK/FK, joint limits, retargeting, ground contacts, transitions, collision proxies, and hand-object clips.

## Artifacts

| Artifact | Path |
|---|---|
| Selection logic | `motionlib/starter_catalog.py` |
| Starter manifest | `library/starter-catalog.json` |
| Regression tests | `test_starter_regression.py` |
| Builder | `scripts/wp07_build_starter_catalog.py` |
| Rig fixtures | `rig_profiles/small-rig.json`, `rig_profiles/tall-rig.json` |
| StoryPipe adapter (WP05) | `motionlib/storypipe_adapter.py` |

## CLI

```bash
motionlib catalog starter build library
motionlib catalog starter regression --library library
```

## Regression axes

| Axis | What the harness checks |
|---|---|
| `ik_fk` | `fk_max_error_m` / `fk_mean_error_m` on `validation.json` |
| `joint_limits` | `jump_count`, below-floor frames |
| `retargeting` | Dual-rig wrist span monotonicity via `dual_rig_retarget_report()` |
| `ground_contacts` | `objects_contacts` + `n_contacts` |
| `motion_transitions` | Transition semantics + `combine_motions()` smoke in tests |
| `collisions` | `wrist_torso_overlap` frame counts, `max_penetration_m` |
| `hand_object` | Pick-up semantics + contact metadata |

## Priority roles (current catalog)

Built from `library/index.json` (393 assets). Roles: dialogue gesture, walk, sit, stand-up, point, wave (pinned golden `00000000000a`), grasp, plus supplemental transition/collision references.

Re-run `scripts/wp07_build_starter_catalog.py` after index changes.

## Limitations

- No dedicated object-mesh penetration GT; collision axis uses wrist–torso overlap only.
- Most Quaternius starter clips are `TECHNICALLY_VALIDATED` but not `PRODUCTION_READY`; use `load_motion(..., require_quality=...)` in production.
- ACCAD dialogue (`ConversationGestures`) remains `needs_review`; talking loops are preferred until reprocessed.
- Mixamo / Meshy skipped per policy.
- Full StoryPipe render proof remains on WP05 evidence paths (`docs/WP05_STORYPIPE.md`).