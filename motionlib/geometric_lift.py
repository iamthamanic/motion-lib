"""Bone-length constrained geometric monocular lift (free, no neural net).

Given 2D joints and template bone lengths, solve per-bone depth magnitudes
with a simple recursive projection model. Used as an optional ensemble member.
Location: motionlib/geometric_lift.py.
"""

from __future__ import annotations

import numpy as np

from .rig import OFFSETS, P


def geometric_lift_frame(
    xy: np.ndarray,
    width: float,
    height: float,
    *,
    focal: float | None = None,
    root_z: float = 2.2,
) -> np.ndarray:
    """Lift one frame (20,2) pixels → (20,3) metres, hip-centred then placed.

    Uses weak-perspective-ish rays through each joint and enforces bone lengths
    along the ray difference (positive depth). Signs of limb depth follow a
    simple heuristic (farther from image centre → slightly larger Z).
    """
    xy = np.asarray(xy, float)
    if focal is None:
        focal = 0.9 * max(float(width), float(height))
    cx, cy = width / 2.0, height / 2.0
    # Ray directions in camera coords (x right, y down, z forward)
    rays = np.column_stack(
        [
            (xy[:, 0] - cx) / focal,
            (xy[:, 1] - cy) / focal,
            np.ones(len(xy)),
        ]
    )
    rays = rays / np.linalg.norm(rays, axis=1, keepdims=True).clip(1e-8)
    Z = np.full(len(xy), float(root_z))
    # Hip at root_z; recurse children
    order = list(range(len(P)))
    for j in order:
        p = P[j]
        if j == 0:
            continue
        length = float(np.linalg.norm(OFFSETS[j]))
        # Solve |Z_j * r_j - Z_p * r_p| ≈ length for Z_j > 0
        rp, rj = rays[p], rays[j]
        zp = Z[p]
        # Quadratic in Z_j: ||Z_j rj - zp rp||^2 = L^2
        a = float(np.dot(rj, rj))
        b = float(-2.0 * zp * np.dot(rj, rp))
        c = float(zp * zp * np.dot(rp, rp) - length * length)
        disc = b * b - 4 * a * c
        if disc < 0:
            Z[j] = zp
            continue
        s = np.sqrt(disc)
        z1 = (-b + s) / (2 * a)
        z2 = (-b - s) / (2 * a)
        cands = [z for z in (z1, z2) if z > 0.2]
        if not cands:
            Z[j] = max(0.3, zp)
            continue
        # Prefer depth continuity + mild foreshortening prior
        Z[j] = min(cands, key=lambda z: abs(z - zp))
    pts = rays * Z[:, None]
    # Convert to MotionLib Y-up (flip Y, keep Z forward-ish then flip Z like MP)
    pts = pts * np.array([1.0, -1.0, -1.0])
    return pts - pts[0]


def geometric_lift_sequence(
    xy_seq: np.ndarray,
    width: float,
    height: float,
    *,
    root_z: float = 2.2,
) -> np.ndarray:
    """Lift (F,20,2) → (F,20,3) hip-relative metres."""
    xy_seq = np.asarray(xy_seq, float)
    out = np.zeros((len(xy_seq), xy_seq.shape[1], 3), float)
    for i, xy in enumerate(xy_seq):
        out[i] = geometric_lift_frame(xy, width, height, root_z=root_z)
    return out
