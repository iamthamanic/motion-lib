"""Monocular depth fusion — preserve limb and root motion in 3D space.

P0: previous ingest zeroed character root Z after fusion, so whole-body forward/
back motion was lost even when MediaPipe world landmarks carried depth. This
module keeps limb-relative Z from the network, estimates root depth from
perspective foreshortening + weak-perspective scale, and exposes a 2D→3D lift
for RTMW3D-style backends.
"""

from __future__ import annotations

import numpy as np

from .rig import OFFSETS, P, unit


def fuse(a, xy):
    """Blend network world directions with image foreshortening constraints."""
    image = xy * [1, -1]
    limbs = [6, 7, 10, 11, 13, 14, 17, 18]
    apparent = [
        np.linalg.norm(image[j] - image[P[j]]) / np.linalg.norm(OFFSETS[j])
        for j in limbs
    ]
    torso = np.linalg.norm(image[2] - image[0]) / 0.54
    shoulder = np.linalg.norm(image[5] - image[9]) / 0.4
    hip = np.linalg.norm(image[12] - image[16]) / 0.21
    lengths = np.array([*apparent, torso, shoulder, hip])
    scale = max(20.0, np.median(lengths))
    # Large spread → perspective / foreshortening: trust network depth more.
    spread = np.std(lengths) / scale
    trust = np.clip((0.145 - spread) / 0.08, 0, 1)
    out = np.zeros_like(a)
    for j in range(1, len(a)):
        p = P[j]
        length = np.linalg.norm(OFFSETS[j])
        uv = (image[j] - image[p]) / scale
        ratio = np.linalg.norm(uv) / length
        model = unit(a[j] - a[p])
        weight = np.clip((ratio - 0.72) / 0.18, 0, 1) * trust
        z = model[2] * (1 - 0.94 * weight)
        fused = np.r_[unit(uv) * np.sqrt(max(0, 1 - z * z)), z]
        if j in (15, 19):
            fused = unit((1 - trust) * model + trust * unit(OFFSETS[j]))
        else:
            fused = unit((1 - weight) * model + weight * fused)
        out[j] = out[p] + length * fused
    # Keep network hip depth signal relative to spine for later root Z.
    out[0] = a[0] * 0  # hip at origin of relative skeleton
    metric = 1 / max(20.0, np.median([torso, torso, np.percentile(apparent, 70)]))
    return out, metric


def root_depth_from_perspective(world, xy_px, width, height, focal_px=None):
    """Estimate absolute root Z (metres) so the character can move forward/back.

    Uses apparent torso scale vs. known rig length and the network's relative
    world Z when available. Returns a signed depth where larger |Z| is farther
    from the camera in camera-looking-down-+Z convention after our Y-up flip.
    """
    world = np.asarray(world, float)
    xy = np.asarray(xy_px, float)
    torso_px = float(np.linalg.norm(xy[2] - xy[0]))
    torso_m = 0.54
    if focal_px is None:
        focal_px = 0.9 * max(width, height)
    # Weak perspective: Z ≈ f * L_metric / L_pixels
    z_from_scale = focal_px * torso_m / max(8.0, torso_px)
    # Network world landmarks are hip-centred; use mean limb Z as prior
    limb_z = world[[5, 6, 7, 9, 10, 11, 13, 14, 17, 18], 2]
    z_net = float(np.median(limb_z)) if np.isfinite(limb_z).all() else 0.0
    # Blend: scale dominates absolute distance; network captures relative change
    z = 0.72 * z_from_scale + 0.28 * (z_from_scale + z_net)
    # Keep a usable forward/back range (±~3 m around typical 2 m standing distance)
    return float(np.clip(z, 0.4, 8.0))


def lift_from_2d(plane_xyz, xy_px):
    """Lift a planar (or weakly-depth) skeleton using foreshortening against the rig."""
    plane = np.asarray(plane_xyz, float).copy()
    xy = np.asarray(xy_px, float)
    fused, _ = fuse(plane, xy)
    # Carry any existing Z on limbs that plane already had
    if plane.shape[1] >= 3 and np.any(np.abs(plane[:, 2]) > 1e-4):
        fused[:, 2] = 0.55 * fused[:, 2] + 0.45 * (plane[:, 2] - plane[0, 2])
    return fused


def apply_root_motion(relative_pts, xy_px, width, height, world_hint=None):
    """Place hip-relative joints into world metres with non-zero depth motion.

    relative_pts: (J, 3) hip at origin
    Returns world points with hip translation including Z.
    """
    scale_xy = 0.54 / max(12.0, float(np.linalg.norm(xy_px[2] - xy_px[0])))
    if world_hint is not None:
        z = root_depth_from_perspective(world_hint, xy_px, width, height)
    else:
        z = root_depth_from_perspective(relative_pts, xy_px, width, height)
    hip = np.array(
        [
            (xy_px[0, 0] - width / 2) * scale_xy,
            (height / 2 - xy_px[0, 1]) * scale_xy,
            z,
        ]
    )
    return relative_pts - relative_pts[0] + hip, scale_xy
