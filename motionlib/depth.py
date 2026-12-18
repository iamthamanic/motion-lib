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


def foreshortening_stats(xy):
    """Apparent limb-scale spread → planar trust in [0, 1].

    High trust = nearly constant apparent scales (motion lies in the image plane).
    Low trust = strong foreshortening — prefer network / fused depth.
    """
    image = np.asarray(xy, float) * [1, -1]
    limbs = [6, 7, 10, 11, 13, 14, 17, 18]
    apparent = [
        np.linalg.norm(image[j] - image[P[j]]) / np.linalg.norm(OFFSETS[j])
        for j in limbs
    ]
    torso = np.linalg.norm(image[2] - image[0]) / 0.54
    shoulder = np.linalg.norm(image[5] - image[9]) / 0.4
    hip = np.linalg.norm(image[12] - image[16]) / 0.21
    lengths = np.array([*apparent, torso, shoulder, hip], float)
    scale = max(20.0, float(np.median(lengths)))
    spread = float(np.std(lengths) / scale)
    trust = float(np.clip((0.145 - spread) / 0.08, 0, 1))
    return dict(
        trust=trust,
        spread=spread,
        scale=scale,
        torso=float(torso),
        apparent=apparent,
        lengths=lengths,
    )


def planar_place(xy, width, height):
    """Image-plane skeleton placement (same convention as capture --planar)."""
    xy = np.asarray(xy, float)
    scale = 0.54 / max(12.0, float(np.linalg.norm(xy[2] - xy[0])))
    a = np.column_stack([xy[:, 0], -xy[:, 1], np.zeros(len(xy))]) * scale
    for ankle in (14, 18):
        a[ankle + 1] = a[ankle] + [0, -0.07, 0.15]
    a = a - a[0] + [
        (xy[0, 0] - width / 2) * scale,
        (height / 2 - xy[0, 1]) * scale,
        0.0,
    ]
    return a


def fuse(a, xy):
    """Blend network world directions with image foreshortening constraints."""
    stats = foreshortening_stats(xy)
    image = np.asarray(xy, float) * [1, -1]
    scale = stats["scale"]
    trust = stats["trust"]
    apparent = stats["apparent"]
    torso = stats["torso"]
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


def adaptive_lift(world, xy, width, height, *, planar_gamma: float = 2.0):
    """Fuse 3D limbs, then blend toward planar placement when foreshortening is low.

    Near-planar clips (e.g. synthetic wave) need mostly image-plane XY to hit
    ≤10 mm synth MPJPE. Strong foreshortening (real treadmill / multi-view)
    prefers the network world landmarks over fuse() — measured Pose2Sim mono
    MPJPE is ~15 mm worse after fuse. planar_gamma≥2 makes planar weight drop
    fast as trust falls. Returns (world_points, meta).
    """
    world = np.asarray(world, float)
    xy = np.asarray(xy, float)
    stats = foreshortening_stats(xy)
    trust = stats["trust"]
    # High trust → planar_w≈1; low trust → planar_w≈0 (pure depth path).
    planar_w = float(trust**planar_gamma)
    fused, metric = fuse(world, xy)
    # Classic hip placement uses fuse metric (metres per pixel), matching 0.2.0.
    z_root = root_depth_from_perspective(world, xy, width, height)
    hip_xy = np.array(
        [
            (xy[0, 0] - width / 2) * metric,
            (height / 2 - xy[0, 1]) * metric,
            z_root,
        ],
        float,
    )
    fused_classic = fused - fused[0] + hip_xy
    # Raw network world with the same hip placement (no foreshortening fuse).
    raw_classic = world - world[0] + hip_xy
    if planar_w < 0.05:
        # Low trust: keep mostly raw MP; only a little fuse for foot tips.
        fuse_w = float(np.clip(trust * 0.35, 0.0, 0.25))
        out = (1.0 - fuse_w) * raw_classic + fuse_w * fused_classic
        meta = {
            "planar_weight": planar_w,
            "foreshortening_trust": trust,
            "foreshortening_spread": stats["spread"],
            "scale_xy": float(metric),
            "root_z": float(out[0, 2]),
            "raw_world_weight": float(1.0 - fuse_w),
        }
        return out, meta
    fused_w, scale_xy = apply_root_motion(fused, xy, width, height, world_hint=world)
    plan = planar_place(xy, width, height)
    # Blend classic fuse (real) with planar (synth) in hip-relative space.
    fr = fused_classic - fused_classic[0]
    pr = plan - plan[0]
    mixed = (1.0 - planar_w) * fr + planar_w * pr
    hip = (1.0 - planar_w) * fused_classic[0] + planar_w * np.array(
        [plan[0, 0], plan[0, 1], fused_w[0, 2] * (1.0 - planar_w)], float
    )
    out = mixed - mixed[0] + hip
    meta = {
        "planar_weight": planar_w,
        "foreshortening_trust": trust,
        "foreshortening_spread": stats["spread"],
        "scale_xy": float(scale_xy if planar_w > 0.5 else metric),
        "root_z": float(out[0, 2]),
        "raw_world_weight": 0.0,
    }
    return out, meta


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
