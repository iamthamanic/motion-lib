"""Pure-Python BVH reader → world joint positions (no Blender required).

Purpose: ingest CMU / ACCAD / research BVH archives in CI and batch jobs.
Location: motionlib/importers/bvh_native.py
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation as R

from .base import ClipSpec, ExtractReport
from .bone_map import build_index_map, coverage, map_bone_name
from .normalize import (
    fk_reconstruction_stats,
    normalize_imported_points,
    reground_root_from_fk,
)
from ..rig import N, calibrate_offsets, fk, solve


def _parse_hierarchy(lines: list[str]) -> tuple[list[dict], int]:
    joints: list[dict] = []
    stack: list[int] = []
    i = 0
    while i < len(lines):
        parts = lines[i].split()
        if not parts:
            i += 1
            continue
        tok = parts[0].upper()
        if tok in ("ROOT", "JOINT"):
            name = parts[1]
            j = {
                "name": name,
                "parent": stack[-1] if stack else -1,
                "offset": np.zeros(3),
                "channels": [],
                "channel_offset": 0,
            }
            joints.append(j)
            stack.append(len(joints) - 1)
            i += 1
        elif tok == "OFFSET":
            joints[stack[-1]]["offset"] = np.array(
                [float(parts[1]), float(parts[2]), float(parts[3])]
            )
            i += 1
        elif tok == "CHANNELS":
            n = int(parts[1])
            ch = parts[2 : 2 + n]
            joints[stack[-1]]["channels"] = ch
            i += 1
        elif tok == "END" and len(parts) > 1 and parts[1].upper() == "SITE":
            while i < len(lines) and "}" not in lines[i]:
                i += 1
            i += 1
        elif tok == "}":
            stack.pop()
            i += 1
        elif tok == "MOTION":
            break
        else:
            i += 1
    cursor = 0
    for j in joints:
        j["channel_offset"] = cursor
        cursor += len(j["channels"])
    return joints, i


def _euler_matrix(channels: list[str], values: list[float]):
    pos = np.zeros(3)
    axes = []
    angles = []
    axis_map = {
        "Xrotation": "x", "Yrotation": "y", "Zrotation": "z",
        "Xposition": 0, "Yposition": 1, "Zposition": 2,
    }
    for ch, v in zip(channels, values):
        if ch.endswith("position"):
            pos[axis_map[ch]] = v
        else:
            axes.append(axis_map[ch])
            angles.append(v)
    if not axes:
        rot = R.identity()
    else:
        seq = "".join(axes).upper()
        rot = R.from_euler(seq, angles, degrees=True)
    return pos, rot


def _fk_bvh(joints: list[dict], frame: np.ndarray) -> dict[str, np.ndarray]:
    world_pos: dict[int, np.ndarray] = {}
    world_rot: dict[int, R] = {}
    names: dict[str, np.ndarray] = {}
    for idx, j in enumerate(joints):
        off = int(j["channel_offset"])
        nch = len(j["channels"])
        vals = frame[off : off + nch].tolist() if nch else []
        while len(vals) < nch:
            vals.append(0.0)
        pos_delta, local_rot = _euler_matrix(j["channels"], vals)
        parent = j["parent"]
        if parent < 0:
            wrot = local_rot
            wpos = j["offset"] + pos_delta
        else:
            wrot = world_rot[parent] * local_rot
            wpos = world_pos[parent] + world_rot[parent].apply(j["offset"] + pos_delta)
        world_pos[idx] = wpos
        world_rot[idx] = wrot
        names[j["name"]] = wpos
    return names


def read_bvh(path: Path, *, unit_scale: float | None = None) -> ExtractReport:
    path = Path(path)
    text = path.read_text(encoding="utf8", errors="replace")
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    joints, motion_i = _parse_hierarchy(lines)
    warnings: list[str] = []
    errors: list[str] = []
    if not joints:
        return ExtractReport(path, "bvh", [], errors=["empty hierarchy"])

    frames = 0
    frame_time = 1 / 30.0
    data_start = motion_i
    for i in range(motion_i, len(lines)):
        low = lines[i].lower()
        if low.startswith("frames:"):
            frames = int(lines[i].split(":")[1].strip())
        elif low.startswith("frame time:"):
            frame_time = float(lines[i].split(":")[1].strip())
            data_start = i + 1
            break
    fps = 1.0 / frame_time if frame_time > 0 else 30.0
    rows = []
    for ln in lines[data_start:]:
        if not ln or ln[0].isalpha():
            continue
        rows.append([float(x) for x in ln.split()])
    if frames and len(rows) > frames:
        rows = rows[:frames]
    if len(rows) < 2:
        return ExtractReport(path, "bvh", [], errors=["need ≥2 motion frames"])

    scale = unit_scale
    if scale is None:
        offs = np.linalg.norm([j["offset"] for j in joints], axis=1)
        med = float(np.median(offs[offs > 0])) if np.any(offs > 0) else 1.0
        scale = 0.01 if med > 0.5 else 1.0
        if scale == 0.01:
            warnings.append("scaled BVH offsets/positions from cm→m")

    bone_names = [j["name"] for j in joints]
    cov = coverage(bone_names)
    if not cov["ok"]:
        warnings.append(f"incomplete bone map missing={cov['missing']}")

    index_map = build_index_map(bone_names)
    pts = np.zeros((len(rows), len(N), 3), dtype=float)
    for fi, row in enumerate(rows):
        arr = np.array(row, dtype=float)
        world = _fk_bvh(joints, arr)
        for src_i, dst_i in index_map.items():
            pts[fi, dst_i] = world[bone_names[src_i]] * scale
        if np.any(pts[fi, 0]):
            rest = fk(pts[fi, 0][None, :], np.tile([0, 0, 0, 1.0], (1, len(N), 1)))[0]
            for j in range(len(N)):
                if np.allclose(pts[fi, j], 0) and j != 0:
                    pts[fi, j] = rest[j]

    hip_name = next(
        (j["name"] for j in joints if map_bone_name(j["name"]) == "Hips"),
        joints[0]["name"],
    )
    clip = ClipSpec(
        name=path.stem,
        points=pts,
        fps=float(fps),
        source_format="bvh",
        bone_names=bone_names,
        meta={"coverage": cov, "unit_scale": scale, "hip": hip_name},
        mapped=True,
    )
    return ExtractReport(path, "bvh", [clip], warnings=warnings, errors=errors)


def points_to_motion(
    points: np.ndarray,
    fps: float,
    *,
    return_meta: bool = False,
) -> tuple[np.ndarray, np.ndarray] | tuple[np.ndarray, np.ndarray, np.ndarray, dict]:
    """Fit MotionLib root + local quats; calibrate bone lengths to subject."""
    pts, trace = normalize_imported_points(points, fps)
    offsets = calibrate_offsets(pts)
    root = np.asarray(pts[:, 0], dtype=float).copy()
    q = solve(pts, offsets)
    root, _ = reground_root_from_fk(root, q, offsets)
    recon = fk(root, q, offsets)
    trace.update(fk_reconstruction_stats(pts, recon))
    if return_meta:
        return root, q, offsets, trace
    return root, q
