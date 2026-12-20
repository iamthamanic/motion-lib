# Foot / ground contact IK (Studio + library)

## What it does

After monocular 3D pose estimation (Quality / Production ingest), MotionLib can run **foot-ground IK** (`foot_ground_ik`, default **on** for Quality):

1. **Ground plane** — shifts the clip so the low percentile of foot/toe height sits at \(y = 0\).
2. **Contact lock** — on estimated planted intervals (low height + low horizontal foot speed), pulls feet toward the ground and **damps XZ skate** relative to the contact anchor.
3. **Re-fit** — `solve()` + bone-length enforcement so `motion.json` FK playback stays consistent (BVH/CMU paths unchanged).

Hand/object **3D contact IK** (`ik_correct`) remains Production-only and does not replace foot-ground IK.

## Tradeoffs (read before disabling)

| Benefit | Cost |
|--------|------|
| Less floating / skating in Studio and exports | Wrong contact detection → feet can “stick” during jumps or slides |
| Honest `max_foot_float_m`, `foot_skate_m` in `validation.json` | Does **not** fix mono MPJPE (~53 mm WP08); single-camera depth ambiguity remains |
| Cheap post-process (no extra model inference) | Aggressive lock can flatten subtle weight shifts |

**Not achievable:** pixel-perfect mono skeleton vs. the original video from one camera. This path maximizes **perceived contact quality** for library playback.

## Studio Upload

- Checkbox **Fuß-Boden-Kontakt (IK nach der Schätzung)** — default **on**.
- Uncheck for aerial motion, skating, or when feet are off-frame.
- Viewer shows quality lines + **green floor ellipses** on planted frames (`contacts.json` `estimated_ground`).

## Reprocess existing library

Video-ingest assets only (not CMU/BVH-only packages):

```bash
# Entire local library (~/.motionlib/library or ./library)
python -m motionlib.cli reprocess-feet --library "$HOME/.motionlib/library"

# Or project library
python -m motionlib.cli reprocess-feet --library library --report library/reports/foot-reprocess.json

# One asset
python -m motionlib.cli reprocess-feet --id <12-char-id>

# Dry-run metrics only
python -m motionlib.cli reprocess-feet --dry-run --limit 20
```

Equivalent standalone script:

```bash
python -m motionlib.reprocess_foot --library library
```

Manifest `source.foot_ground_ik` and `validation.json` foot metrics are updated; previews (`preview.mp4`, `motion.glb`) are regenerated.

## Residual limits

- WP08 real mono MPJPE gate (**≤ 50 mm**) is unchanged; foot IK is **not** a substitute for multicam or mocap ground truth.
- Contact intervals are heuristic; occluded feet → missed plants or false plants.
- Production `ik_correct` for props/grips is separate and still requires `contacts_3d`.