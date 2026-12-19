"""Import-time normalization for rig mocap (BVH/FBX points → MotionLib solve).

Purpose: strip reference poses, meters + Y-up ground alignment, subject offsets.
Location: motionlib/importers/normalize.py
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ..rig import N

FOOT_JOINTS = (14, 15, 18, 19)


def strip_leading_reference_pose(
    points: np.ndarray,
    fps: float,
    *,
    ratio: float = 3.0,
    min_mps: float = 4.0,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Drop frame 0 when it looks like a static reference (CMU mirror T-pose)."""
    pts = np.asarray(points, dtype=float)
    if len(pts) < 3:
        return pts, {"reference_frames_stripped": 0}
    steps = np.linalg.norm(np.diff(pts, axis=0), axis=-1).max(axis=1)
    window = steps[1 : min(31, len(steps))]
    med = float(np.median(window)) if len(window) else 0.0
    rel = ratio * max(med, 1e-6)
    if steps[0] > rel or steps[0] * fps > min_mps:
        return pts[1:], {
            "reference_frames_stripped": 1,
            "reference_strip_peak_mps": float(steps[0] * fps),
        }
    return pts, {"reference_frames_stripped": 0}


def align_ground_plane(
    points: np.ndarray,
    *,
    foot_indices: tuple[int, ...] = FOOT_JOINTS,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Shift Y so the lowest foot landmark across the clip sits at y=0."""
    pts = np.asarray(points, dtype=float).copy()
    floor = float(pts[:, foot_indices, 1].min())
    pts[:, :, 1] -= floor
    return pts, {"ground_shift_m": floor}


def normalize_imported_points(
    points: np.ndarray,
    fps: float,
    meta: dict[str, Any] | None = None,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Reference-pose strip + ground plane for external mocap point streams."""
    trace: dict[str, Any] = dict(meta or {})
    pts, s0 = strip_leading_reference_pose(points, fps)
    trace.update(s0)
    pts, s1 = align_ground_plane(pts)
    trace.update(s1)
    trace["import_normalize"] = "v1"
    return pts, trace


def fk_reconstruction_stats(
    target: np.ndarray,
    reconstructed: np.ndarray,
) -> dict[str, Any]:
    """Max/mean FK position error vs source points (meters)."""
    err = np.linalg.norm(np.asarray(target) - np.asarray(reconstructed), axis=-1)
    return {
        "fk_max_error_m": float(np.nanmax(err)),
        "fk_mean_error_m": float(np.nanmean(err)),
    }


def reground_root_from_fk(
    root: np.ndarray,
    q: np.ndarray,
    offsets: np.ndarray,
    *,
    foot_indices: tuple[int, ...] = FOOT_JOINTS,
) -> tuple[np.ndarray, float]:
    """After solve, lift root so FK foot points are not below the floor plane."""
    from ..rig import fk

    root = np.asarray(root, dtype=float).copy()
    pts = fk(root, q, offsets)
    floor = float(pts[:, foot_indices, 1].min())
    if floor < -1e-5:
        root[:, 1] -= floor
    return root, floor