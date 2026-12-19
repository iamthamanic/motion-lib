"""Local geometric enrichment for library catalog rows (WP04).

Derives motion phases, poses, intensity, root motion, and loopability from
motion.json (+ optional hands/contacts) without cloud AI services.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from .core import read
from .quality_status import _norm_legacy
from .rig import N, P, fk

# Index positions for region grouping
_IDX = {n: i for i, n in enumerate(N)}
_UPPER = {_IDX[x] for x in ("LeftShoulder", "RightShoulder", "LeftArm", "RightArm", "LeftForeArm", "RightForeArm", "LeftHand", "RightHand", "Neck", "Head")}
_LOWER = {_IDX[x] for x in ("LeftUpLeg", "RightUpLeg", "LeftLeg", "RightLeg", "LeftFoot", "RightFoot", "LeftToeBase", "RightToeBase")}
_CORE = {_IDX[x] for x in ("Hips", "Spine")}


def _load_motion(path: Path) -> dict[str, Any] | None:
    mp = path / "motion.json"
    if not mp.exists():
        return None
    return read(mp)


def _joint_speeds(pos: np.ndarray, fps: float) -> np.ndarray:
    """Per-joint speed (m/s), shape (frames-1, joints)."""
    if len(pos) < 2:
        return np.zeros((0, pos.shape[1]))
    return np.linalg.norm(np.diff(pos, axis=0), axis=2) * float(fps)


def _pose_snapshot(pos: np.ndarray, frame: int) -> dict[str, Any]:
    """Compact pose labels at one frame."""
    f = int(np.clip(frame, 0, len(pos) - 1))
    p = pos[f]
    head_y = float(p[_IDX["Head"], 1])
    lh = float(p[_IDX["LeftHand"], 1])
    rh = float(p[_IDX["RightHand"], 1])
    hip_y = float(p[_IDX["Hips"], 1])
    lfoot = float(p[_IDX["LeftFoot"], 1])
    rfoot = float(p[_IDX["RightFoot"], 1])
    knee_bend = float(
        np.mean(
            [
                hip_y - float(p[_IDX["LeftLeg"], 1]),
                hip_y - float(p[_IDX["RightLeg"], 1]),
            ]
        )
    )
    facing = float(p[_IDX["Hips"], 2] - p[_IDX["Spine"], 2])
    return {
        "frame": f,
        "hand_left_above_shoulder": lh > float(p[_IDX["LeftShoulder"], 1]) + 0.05,
        "hand_right_above_shoulder": rh > float(p[_IDX["RightShoulder"], 1]) + 0.05,
        "hands_above_head": lh > head_y - 0.05 and rh > head_y - 0.05,
        "crouch_depth_m": max(0.0, 0.95 - knee_bend),
        "feet_low_m": min(lfoot, rfoot) - hip_y,
        "root_height_m": hip_y,
        "facing_delta_z": facing,
    }


def _active_regions(speeds: np.ndarray) -> list[str]:
    if speeds.size == 0:
        return ["body"]
    mean_speed = speeds.mean(axis=0)
    thr = max(0.12, float(np.percentile(mean_speed, 75)))
    regions = []
    if any(mean_speed[i] >= thr for i in _UPPER):
        regions.append("upper_body")
    if any(mean_speed[i] >= thr for i in _LOWER):
        regions.append("lower_body")
    if any(mean_speed[i] >= thr for i in _CORE):
        regions.append("core")
    lh, rh = _IDX["LeftHand"], _IDX["RightHand"]
    if mean_speed[lh] >= thr * 0.8 or mean_speed[rh] >= thr * 0.8:
        regions.append("hands")
    return regions or ["body"]


def _motion_phases(root_xy_speed: np.ndarray, fps: float) -> list[dict[str, Any]]:
    if len(root_xy_speed) < 3:
        return [{"name": "full", "start_frame": 0, "end_frame": max(0, len(root_xy_speed))}]
    thr = max(0.15, float(np.percentile(root_xy_speed, 40)))
    phases: list[dict[str, Any]] = []
    labels = []
    for v in root_xy_speed:
        if v < thr * 0.35:
            labels.append("idle")
        elif v < thr:
            labels.append("transition")
        else:
            labels.append("locomotion")
    # merge consecutive
    start = 0
    for i in range(1, len(labels)):
        if labels[i] != labels[start]:
            phases.append(
                {"name": labels[start], "start_frame": start, "end_frame": i}
            )
            start = i
    phases.append({"name": labels[start], "start_frame": start, "end_frame": len(labels)})
    return phases[:8]


def _key_pose_frames(pos: np.ndarray, speeds: np.ndarray) -> list[dict[str, Any]]:
    n = len(pos)
    if n == 0:
        return []
    picks = {0, n - 1}
    if speeds.size:
        picks.add(int(np.argmax(speeds.mean(axis=1))) + 1)
        lh = speeds[:, _IDX["LeftHand"]]
        rh = speeds[:, _IDX["RightHand"]]
        picks.add(int(np.argmax(lh + rh)) + 1)
    out = []
    for fr in sorted(picks):
        snap = _pose_snapshot(pos, fr)
        out.append({"frame": snap["frame"], "role": "start" if fr == 0 else "end" if fr == n - 1 else "peak", "pose": snap})
    return out[:6]


def _loopability(pos: np.ndarray, root: np.ndarray) -> dict[str, Any]:
    if len(pos) < 4:
        return {"loopable": False, "start_end_rms_m": None, "root_gap_m": None}
    rms = float(np.sqrt(np.mean((pos[0] - pos[-1]) ** 2)))
    root_gap = float(np.linalg.norm(root[-1] - root[0]))
    loopable = rms < 0.18 and root_gap < 0.25
    return {"loopable": loopable, "start_end_rms_m": round(rms, 4), "root_gap_m": round(root_gap, 4)}


def _mirrorability(pos: np.ndarray) -> dict[str, Any]:
    """Compare left vs right limb speed profiles (mirror swap)."""
    if len(pos) < 4:
        return {"mirrorable": True, "left_right_speed_corr": None}
    pairs = [
        (_IDX["LeftArm"], _IDX["RightArm"]),
        (_IDX["LeftLeg"], _IDX["RightLeg"]),
        (_IDX["LeftHand"], _IDX["RightHand"]),
    ]
    corrs = []
    for li, ri in pairs:
        lv = np.linalg.norm(np.diff(pos[:, li], axis=0), axis=1)
        rv = np.linalg.norm(np.diff(pos[:, ri], axis=0), axis=1)
        if lv.std() < 1e-6 and rv.std() < 1e-6:
            corrs.append(1.0)
            continue
        if lv.std() < 1e-6 or rv.std() < 1e-6:
            continue
        c = float(np.corrcoef(lv, rv)[0, 1])
        if np.isfinite(c):
            corrs.append(c)
    corr = float(np.mean(corrs)) if corrs else 0.0
    return {"mirrorable": corr > 0.35, "left_right_speed_corr": round(corr, 4)}


def _root_motion_summary(root: np.ndarray) -> dict[str, Any]:
    root = np.asarray(root, float)
    if len(root) < 2:
        return {
            "horizontal_displacement_m": 0.0,
            "vertical_range_m": 0.0,
            "locomotion": False,
            "in_place": True,
        }
    xz = root[:, [0, 2]]
    horiz = float(np.linalg.norm(xz[-1] - xz[0]))
    z_rng = float(root[:, 1].max() - root[:, 1].min())
    locomotion = horiz >= 0.45
    return {
        "horizontal_displacement_m": round(horiz, 4),
        "vertical_range_m": round(z_rng, 4),
        "locomotion": locomotion,
        "in_place": not locomotion,
    }


def _hand_block(path: Path, speeds: np.ndarray) -> dict[str, Any]:
    has_file = (path / "hands.json").exists()
    active = False
    if speeds.size:
        lh = float(speeds[:, _IDX["LeftHand"]].mean())
        rh = float(speeds[:, _IDX["RightHand"]].mean())
        active = max(lh, rh) > 0.2
    return {
        "has_finger_tracks": has_file,
        "wrist_motion_active": active,
    }


def _intensity(speeds: np.ndarray) -> float:
    if speeds.size == 0:
        return 0.0
    return round(float(np.percentile(speeds, 90)), 4)


def enrich_asset_dir(path: Path, manifest: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return WP04 enrichment dict for one library asset directory."""
    path = Path(path)
    m = manifest if manifest is not None else read(path / "manifest.json")
    fps = float(m.get("fps") or 30)
    frames = int(m.get("frames") or 0)
    motion = _load_motion(path)
    semantic = m.get("semantic") or {}
    prov = m.get("provenance") or m.get("source", {}).get("provenance") or {}
    quality = m.get("quality") or {}
    val_path = path / "validation.json"
    validation = read(val_path) if val_path.exists() else {}

    enrichment: dict[str, Any] = {
        "motion_id": m["id"],
        "package_version": str(m.get("version", "0.1")),
        "description": semantic.get("description") or m.get("title") or "",
        "action_class": semantic.get("action_class"),
        "semantic_tags": list(semantic.get("tags") or []),
        "phases_semantic": list(semantic.get("phases") or []),
        "quality_status": _norm_legacy(quality.get("status") or m.get("acceptance_status")) or "IMPORTED",
        "license": m.get("license", "unreviewed"),
        "credit": m.get("credit"),
        "provenance": {
            "source": prov.get("source") or (m.get("source") or {}).get("dataset"),
            "original_id": prov.get("original_id") or (m.get("source") or {}).get("original_id"),
            "commercial_ok": prov.get("commercial_ok"),
            "redistribute_ok": prov.get("redistribute_ok"),
        },
        "rig": {"name": "motionlib-20", "motion_schema": motion.get("version", "0.1") if motion else None},
        "duration_s": round(frames / fps, 4) if fps else None,
        "fps": m.get("fps"),
        "frames": frames,
        "previews": {
            "preview_mp4": (path / "preview.mp4").exists(),
            "reference_stills": sorted(p.name for p in (path / "keyframes").glob("*") if p.is_file())
            if (path / "keyframes").is_dir()
            else [],
        },
        "reference_files": [n for n in ("reference.json", "keyframes") if (path / n).exists()],
    }

    if not motion:
        enrichment["enrichment_status"] = "no_motion_json"
        return enrichment

    root = np.asarray(motion["root"], float)
    rots = np.asarray(motion["rotations"], float)
    offsets = np.asarray(motion.get("offsets"), float) if motion.get("offsets") is not None else None
    if offsets is not None and len(offsets) == len(N):
        pos = fk(root, rots, offsets)
    else:
        pos = fk(root, rots)
    speeds = _joint_speeds(pos, fps)
    root_xy = np.linalg.norm(np.diff(root[:, [0, 2]], axis=0), axis=1) * fps if len(root) > 1 else np.array([])

    enrichment.update(
        {
            "enrichment_status": "ok",
            "intensity": _intensity(speeds),
            "body_regions": _active_regions(speeds),
            "hands": _hand_block(path, speeds),
            "root_motion": _root_motion_summary(root),
            "start_pose": _pose_snapshot(pos, 0),
            "end_pose": _pose_snapshot(pos, len(pos) - 1),
            "motion_phases": _motion_phases(root_xy, fps),
            "key_poses": _key_pose_frames(pos, speeds),
            "loopability": _loopability(pos, root),
            "mirrorability": _mirrorability(pos),
            "objects_contacts": _contact_summary(path),
            "validation_summary": {
                "jump_count": validation.get("jump_count", quality.get("jump_count")),
                "coverage": validation.get("coverage", quality.get("coverage")),
            },
        }
    )
    return enrichment


def _contact_summary(path: Path) -> dict[str, Any]:
    cpath = path / "contacts.json"
    if not cpath.exists():
        return {"types": [], "has_object_proxy": False}
    raw = json.loads(cpath.read_text(encoding="utf8"))
    if not isinstance(raw, list):
        return {"types": [], "has_object_proxy": False}
    types = sorted({c.get("type") for c in raw if isinstance(c, dict) and c.get("type")})
    obj = any(c.get("type") == "contact_3d" for c in raw if isinstance(c, dict))
    return {"types": types, "has_object_proxy": obj}