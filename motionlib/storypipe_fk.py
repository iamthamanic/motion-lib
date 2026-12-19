"""FK joint transfer: MotionLib motion.json → StoryPipe pose specs (not pose-name quantization)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from .retarget import project
from .rig import N

TRANSFER_SCHEMA = "motionlib.storypipe.fk_transfer/1"


def _signed_angle_xy(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> float:
    v1 = a[:2] - b[:2]
    v2 = c[:2] - b[:2]
    if np.linalg.norm(v1) < 1e-8 or np.linalg.norm(v2) < 1e-8:
        return 0.0
    return float(np.degrees(np.arctan2(np.cross(v1, v2), np.dot(v1, v2))))


def frame_storypipe_spec(positions: np.ndarray, neutral: np.ndarray) -> dict[str, Any]:
    idx = {n: i for i, n in enumerate(N)}
    hips, spine, neck, head = (idx[j] for j in ("Hips", "Spine", "Neck", "Head"))
    joints: dict[str, dict[str, float]] = {}
    for sp, a, b, c in (
        ("upper_arm_l", "LeftShoulder", "LeftArm", "LeftForeArm"),
        ("fore_arm_l", "LeftArm", "LeftForeArm", "LeftHand"),
        ("upper_arm_r", "RightShoulder", "RightArm", "RightForeArm"),
        ("fore_arm_r", "RightArm", "RightForeArm", "RightHand"),
    ):
        ai, bi, ci = idx[a], idx[b], idx[c]
        ang = _signed_angle_xy(positions[ai], positions[bi], positions[ci]) - _signed_angle_xy(
            neutral[ai], neutral[bi], neutral[ci]
        )
        joints[sp] = {"rot": round(-ang, 2)}
    torso = _signed_angle_xy(positions[hips], positions[spine], positions[neck]) - _signed_angle_xy(
        neutral[hips], neutral[spine], neutral[neck]
    )
    head_a = _signed_angle_xy(positions[spine], positions[neck], positions[head]) - _signed_angle_xy(
        neutral[spine], neutral[neck], neutral[head]
    )
    return {"torso": round(-torso, 2), "head": round(-head_a, 2), "joints": joints}


def build_fk_transfer_sidecar(
    motion_pkg: Path,
    profile: dict[str, Any],
    *,
    max_frames: int | None = None,
    stride: int = 1,
) -> dict[str, Any]:
    proj = project(motion_pkg, profile)
    pos = np.array(proj["positions"], dtype=float)
    n = min(len(pos), max_frames) if max_frames else len(pos)
    indices = list(range(0, n, max(1, stride)))
    neutral = pos[0]
    specs = [frame_storypipe_spec(pos[i], neutral) for i in indices]
    hip, fl, fr, wl, wr = pos[:n, 0], pos[:n, 15], pos[:n, 19], pos[:n, 7], pos[:n, 11]
    return {
        "schema": TRANSFER_SCHEMA,
        "rig": "katulu_rig2",
        "fps": proj["fps"],
        "frame_indices": indices,
        "specs": specs,
        "transfer_mode": "fk_joint_angles",
        "verification": {
            "frames": n,
            "hip_displacement_m": round(float(np.linalg.norm(hip[-1, :2] - hip[0, :2])), 5) if n > 1 else 0.0,
            "hip_y_range_m": round(float(hip[:, 1].max() - hip[:, 1].min()), 5),
            "min_foot_y_m": round(float(min(fl[:, 1].min(), fr[:, 1].min())), 5),
            "wrist_span_mean_m": round(float(np.linalg.norm(wl - wr, axis=-1).mean()), 5),
        },
    }