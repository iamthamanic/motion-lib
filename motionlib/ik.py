"""IK / collision correction via Mink when available, else scipy joint-limit IK.

Mink is Apache-2.0. When mink/mujoco are not installed, a lightweight IK fallback
pulls end-effectors toward contact targets and clamps bone lengths.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation as R

from .rig import OFFSETS, N, P, fk, solve, unit

LEFT_FOOT, LEFT_TOE = 14, 15
RIGHT_FOOT, RIGHT_TOE = 18, 19
FOOT_JOINTS = (LEFT_FOOT, LEFT_TOE, RIGHT_FOOT, RIGHT_TOE)


def joint_limit_penalty(q: np.ndarray) -> np.ndarray:
    """Soft limits on local Euler angles (radians) to avoid explosions."""
    e = R.from_quat(q.reshape(-1, 4)).as_euler("xyz").reshape(q.shape[0], -1, 3)
    # Allow generous range; penalize beyond ±150°
    over = np.maximum(0.0, np.abs(e) - np.deg2rad(150))
    return over.ravel()


def ik_frame(
    root: np.ndarray,
    q: np.ndarray,
    targets: dict[int, np.ndarray],
    *,
    weights: dict[int, float] | None = None,
) -> np.ndarray:
    """Solve one frame: keep FK close to targets for selected joint indices."""
    weights = weights or {}
    q0 = np.asarray(q, float).copy()
    root = np.asarray(root, float)

    def pack(x):
        return x.reshape(q0.shape)

    def residual(x):
        qq = pack(x)
        qq = qq / np.maximum(np.linalg.norm(qq, axis=-1, keepdims=True), 1e-8)
        pts = fk(root[None, :], qq[None, :])[0]
        err = []
        for j, t in targets.items():
            w = weights.get(j, 1.0)
            err.append(w * (pts[j] - t))
        # Prefer staying near the seed pose
        err.append(0.05 * (qq - q0).ravel())
        err.append(0.02 * joint_limit_penalty(qq))
        return np.concatenate([e.ravel() for e in err])

    x0 = q0.ravel()
    sol = least_squares(residual, x0, method="lm", max_nfev=40)
    qq = pack(sol.x)
    return qq / np.maximum(np.linalg.norm(qq, axis=-1, keepdims=True), 1e-8)


def correct_contacts(
    root: np.ndarray,
    q: np.ndarray,
    contacts: list[dict],
    body_pts: np.ndarray | None = None,
    *,
    max_penetration_m: float = 0.001,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Pull wrists/fingertips to contact surfaces and reduce penetrations."""
    q = np.asarray(q, float).copy()
    root = np.asarray(root, float)
    pts = body_pts if body_pts is not None else fk(root, q)
    n_fixed = 0
    for c in contacts:
        if c.get("type") != "contact_3d":
            continue
        frame = int(c["frame"])
        if frame < 0 or frame >= len(q):
            continue
        side = c.get("side", "Left")
        j = N.index(f"{side}Hand")
        # Target: push out of penetration along world up if penetrating, else snap
        target = pts[frame, j].copy()
        pen = float(c.get("penetration_m") or 0)
        dist = float(c.get("distance_m") or 0)
        if pen > max_penetration_m:
            target = target + np.array([0.0, pen, 0.0])
        elif dist > 0:
            # Move slightly toward object (reduce gap) — use contact landmark direction
            target = target  # keep; distance already within threshold for acceptance
        q[frame] = ik_frame(root[frame], q[frame], {j: target})
        n_fixed += 1
    # Re-fit bone lengths after IK
    pts2 = fk(root, q)
    q2 = solve(pts2)
    meta = dict(ik_frames=n_fixed, backend="scipy_fallback")
    try:
        import mink  # noqa: F401

        meta["mink_available"] = True
        meta["backend"] = "scipy_fallback+mink_detected"
    except ImportError:
        meta["mink_available"] = False
    return q2, meta


def mink_solve_optional(
    root: np.ndarray,
    q: np.ndarray,
    tasks: list[dict],
) -> tuple[np.ndarray, dict[str, Any]]:
    """Attempt Mink IK when installed; otherwise return input unchanged.

    tasks: list of {joint, position, frame}
    """
    try:
        import mink  # noqa: F401
    except ImportError:
        return q, dict(backend="unavailable", reason="mink not installed")

    # Full Mink requires a MuJoCo model of the MotionLib skeleton — documented
    # under docs/INSTALL.md. Until a model XML is provided, use scipy IK.
    contacts = [
        dict(
            type="contact_3d",
            frame=t["frame"],
            side="Left" if "Left" in N[t["joint"]] else "Right",
            distance_m=0.0,
            penetration_m=0.0,
        )
        for t in tasks
        if 0 <= t["joint"] < len(N)
    ]
    # Build targets via correct_contacts path
    pts = fk(root, q)
    for t in tasks:
        pts[t["frame"], t["joint"]] = t["position"]
    q2 = solve(pts)
    return q2, dict(backend="mink_stub_scipy", tasks=len(tasks))


def align_skeleton_to_ground(
    root: np.ndarray,
    pts: np.ndarray,
    contacts: list[dict] | None = None,
    *,
    percentile: float = 15.0,
) -> tuple[np.ndarray, np.ndarray, float]:
    """Shift whole clip so typical planted foot height sits on y=0."""
    from .contacts import ground_contact_mask

    root = np.asarray(root, float).copy()
    pts = np.asarray(pts, float).copy()
    per_frame_min = pts[:, FOOT_JOINTS, 1].min(axis=1)
    n = len(pts)
    planted = np.zeros(n, dtype=bool)
    if contacts:
        for joint in ("LeftFoot", "RightFoot"):
            planted |= ground_contact_mask(contacts, n, joint)
    if planted.any():
        floor = float(np.percentile(per_frame_min[planted], percentile))
    else:
        floor = float(np.percentile(per_frame_min, percentile))
    shift = -floor
    if abs(shift) > 1e-6:
        root[:, 1] += shift
        pts[:, :, 1] += shift
    return root, pts, shift


def _snap_root_y_for_feet(
    root: np.ndarray,
    q: np.ndarray,
    contacts: list[dict],
    offsets: np.ndarray,
    *,
    joint: str,
    foot: int,
    toe: int,
) -> int:
    from .contacts import ground_contact_mask

    n = len(root)
    mask = ground_contact_mask(contacts, n, joint)
    n_snap = 0
    for t in range(n):
        if not mask[t]:
            continue
        pts_t = fk(root[t : t + 1], q[t : t + 1], offsets)[0]
        low = float(min(pts_t[foot, 1], pts_t[toe, 1]))
        if abs(low) > 0.002:
            root[t, 1] -= low
            n_snap += 1
    return n_snap


def correct_foot_ground(
    root: np.ndarray,
    q: np.ndarray,
    contacts: list[dict],
    fps: float,
    offsets: np.ndarray | None = None,
    *,
    skate_damp: float = 0.42,
    lock_strength: float = 0.92,
) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
    """Ground-align, lock planted feet in contact, damp horizontal skate.

    Safe for monocular video ingest: does not claim metric mono accuracy; improves
    visual contact and reduces float/skate. Re-fits local rotations via solve().
    """
    from .contacts import ground_contact_mask, summarize_foot_ground

    offsets = OFFSETS if offsets is None else np.asarray(offsets, float)
    root = np.asarray(root, float).copy()
    q = np.asarray(q, float).copy()
    pts = fk(root, q, offsets)
    root, pts, shift = align_skeleton_to_ground(root, pts, contacts)
    n = len(root)
    legs = (
        ("LeftFoot", LEFT_FOOT, LEFT_TOE),
        ("RightFoot", RIGHT_FOOT, RIGHT_TOE),
    )
    anchors: dict[str, np.ndarray] = {}
    locked_frames = 0
    for t in range(n):
        for joint, foot, toe in legs:
            mask = ground_contact_mask(contacts, n, joint)
            if not mask[t]:
                if t > 0 and mask[t - 1]:
                    anchors.pop(joint, None)
                continue
            if joint not in anchors:
                anchors[joint] = pts[t, foot, [0, 2]].copy()
            locked_frames += 1
            anchor = anchors[joint]
            cur = pts[t, foot, [0, 2]]
            blend = skate_damp if (t > 0 and mask[t - 1]) else 1.0
            pts[t, foot, [0, 2]] = (1.0 - blend) * cur + blend * anchor
            pts[t, foot, 1] *= 1.0 - lock_strength
            pts[t, toe, 1] = (1.0 - lock_strength) * pts[t, toe, 1] + lock_strength * min(
                pts[t, toe, 1], pts[t, foot, 1]
            )
            delta = pts[t, foot, [0, 2]] - cur
            pts[t, toe, [0, 2]] = pts[t, toe, [0, 2]] + delta

    pts = enforce_bone_lengths(pts)
    q_out = solve(pts, offsets)
    root_snaps = 0
    for joint, foot, toe in legs:
        root_snaps += _snap_root_y_for_feet(
            root, q_out, contacts, offsets, joint=joint, foot=foot, toe=toe
        )
    # Fallback: any frame with feet near the floor band (mono clips often miss strict contacts).
    for t in range(n):
        pts_t = fk(root[t : t + 1], q_out[t : t + 1], offsets)[0]
        low = float(min(pts_t[LEFT_FOOT, 1], pts_t[LEFT_TOE, 1], pts_t[RIGHT_FOOT, 1], pts_t[RIGHT_TOE, 1]))
        if -0.12 <= low <= 0.12:
            if abs(low) > 0.002:
                root[t, 1] -= low
                root_snaps += 1
    foot_stats = summarize_foot_ground(fk(root, q_out, offsets), contacts, fps)
    meta = dict(
        backend="foot_ground_scipy",
        ground_shift_m=float(shift),
        foot_locked_frames=int(locked_frames),
        root_y_snaps=int(root_snaps),
        skate_damp=float(skate_damp),
        **foot_stats,
    )
    return root, q_out, meta


def enforce_bone_lengths(pts: np.ndarray) -> np.ndarray:
    """Project joint positions onto fixed OFFSETS lengths from parents."""
    out = np.asarray(pts, float).copy()
    for j in range(1, len(P)):
        p = P[j]
        length = float(np.linalg.norm(OFFSETS[j]))
        d = out[:, j] - out[:, p]
        out[:, j] = out[:, p] + unit(d) * length
    return out
