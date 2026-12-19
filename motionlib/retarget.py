"""Rescale / axis-align FK onto compatible skeletons; StoryPipe clip matching."""

from __future__ import annotations

import numpy as np
from scipy.spatial.transform import Rotation as R

from pathlib import Path

from .core import read, validate
from .rig import N, P, fk


def _resolve_motion_dir(ref_id: str) -> Path:
    """Resolve a motion id from MOTIONLIB_HOME, repo library/, or golden/."""
    import re

    from .core import LIB, get

    if not re.fullmatch(r"[a-f0-9]{12}", ref_id):
        raise ValueError("Ungültige Motion-ID")
    try:
        return get(ref_id)
    except ValueError:
        pass
    for base in (Path("library") / "assets", Path("library"), Path("golden")):
        p = base / ref_id
        if (p / "manifest.json").is_file():
            return p
    if (LIB / ref_id / "manifest.json").is_file():
        return LIB / ref_id
    raise ValueError("Unbekannte Motion")


def _axis_matrix(axes: dict) -> np.ndarray:
    """Build a 3x3 from named source axes → MotionLib (X right, Y up, Z forward)."""
    labels = {"x": 0, "y": 1, "z": 2, "+x": 0, "+y": 1, "+z": 2, "-x": 0, "-y": 1, "-z": 2}
    signs = {"x": 1, "y": 1, "z": 1, "+x": 1, "+y": 1, "+z": 1, "-x": -1, "-y": -1, "-z": -1}
    # profile axes: {"x": "+x", "y": "+z", "z": "-y"} maps target local → MotionLib
    mat = np.eye(3)
    if not axes:
        return mat
    cols = []
    for ml_axis in ("x", "y", "z"):
        src = axes.get(ml_axis, "+" + ml_axis)
        idx = labels[src.lower()]
        sign = signs[src.lower()]
        col = np.zeros(3)
        col[idx] = sign
        cols.append(col)
    return np.stack(cols, axis=1)


def project(path, profile):
    """Project motion onto a compatible rig with offsets, root_scale, optional axes."""
    validate(path)
    m = read(path / "motion.json")
    offsets = np.array([profile["offsets"][name] for name in N], dtype=float)
    scale = float(profile["root_scale"])
    if (
        offsets.shape != (20, 3)
        or not np.isfinite(offsets).all()
        or not np.allclose(offsets[0], 0)
        or not 0 < scale < 100
    ):
        raise ValueError("Ungültiges Profil")
    root = np.array(m["root"]) * scale
    q = np.array(m["rotations"])
    axes = profile.get("axes") or profile.get("axis_map")
    if axes:
        A = _axis_matrix(axes)
        # Rotate root translations and re-express local rotations into new basis
        root = root @ A.T
        # q' = R(A) * q * R(A)^T in quaternion form applied per joint world… 
        # For compatible skeletons with identical topology, conjugating local quats:
        R_a = R.from_matrix(A)
        q2 = np.empty_like(q)
        for j in range(q.shape[1]):
            q2[:, j] = (R_a * R.from_quat(q[:, j]) * R_a.inv()).as_quat()
        q = q2
        offsets = offsets @ A.T
    points = fk(root, q, offsets)
    return dict(
        names=N,
        parents=P,
        fps=m["fps"],
        positions=points.round(6).tolist(),
        space="world_m",
        status="needs_review",
        axes_applied=bool(axes),
    )


# Left/right joint index pairs (same topology — mirror swaps these).
_MIRROR_SWAP = (
    (4, 8),
    (5, 9),
    (6, 10),
    (7, 11),
    (12, 16),
    (13, 17),
    (14, 18),
    (15, 19),
)


def resample_motion(motion: dict, target_fps: int, *, target_frames: int | None = None) -> dict:
    """Time-adapt root + local rotations to a new FPS (optional fixed frame count)."""
    root = np.array(motion["root"], dtype=float)
    q = np.array(motion["rotations"], dtype=float)
    src_fps = float(motion["fps"])
    if not 1 <= int(target_fps) <= 120:
        raise ValueError("target_fps ungültig")
    n_src = len(root)
    if target_frames is None:
        target_frames = max(1, round(n_src * target_fps / src_fps))
    if target_frames > 7200:
        raise ValueError("Clip zu lang")
    idx = np.minimum(
        n_src - 1,
        np.rint(np.arange(target_frames) * src_fps / target_fps).astype(int),
    )
    return {
        "root": root[idx].round(6).tolist(),
        "rotations": q[idx].round(6).tolist(),
        "fps": float(target_fps),
        "frames": int(target_frames),
    }


def mirror_motion(motion: dict) -> dict:
    """Mirror L/R on the MotionLib 20-joint skeleton (flip root X, swap paired joints)."""
    root = np.array(motion["root"], dtype=float)
    q = np.array(motion["rotations"], dtype=float)
    root = root.copy()
    root[:, 0] *= -1
    q = q.copy()
    for left, right in _MIRROR_SWAP:
        q[:, [left, right]] = q[:, [right, left]]
        ql, qr = q[:, left].copy(), q[:, right].copy()
        ql[:, 0] *= -1
        ql[:, 2] *= -1
        qr[:, 0] *= -1
        qr[:, 2] *= -1
        q[:, left], q[:, right] = ql, qr
    out = dict(motion)
    out["root"] = root.round(6).tolist()
    out["rotations"] = q.round(6).tolist()
    out["mirrored"] = True
    return out


def combine_motions(*parts: dict, fps: float | None = None) -> dict:
    """Concatenate motions (same skeleton); uses first part's fps unless overridden."""
    if not parts:
        raise ValueError("Keine Motion-Segmente")
    use_fps = float(fps if fps is not None else parts[0]["fps"])
    roots, rots = [], []
    for p in parts:
        if abs(float(p["fps"]) - use_fps) > 1e-3:
            p = resample_motion(p, int(round(use_fps)))
        roots.append(np.array(p["root"], dtype=float))
        rots.append(np.array(p["rotations"], dtype=float))
    root = np.concatenate(roots, axis=0)
    q = np.concatenate(rots, axis=0)
    return {
        "root": root.round(6).tolist(),
        "rotations": q.round(6).tolist(),
        "fps": use_fps,
        "frames": int(len(root)),
        "combined_from": len(parts),
    }


def face_retarget(blendshapes: dict[str, float], mapping: dict[str, str] | None = None) -> dict:
    """Map MediaPipe face blendshapes onto named target morphs (passthrough + remap)."""
    mapping = mapping or {}
    out = {}
    for src, val in blendshapes.items():
        dst = mapping.get(src, src)
        out[dst] = float(val)
    return out


def clip(path, mapping, actor, line):
    """Match root-relative FK poses against curated keyframes from local motions."""
    import re

    from .rig import fk

    validate(path)
    m = read(path / "motion.json")
    target_fps = int(mapping["fps"])
    if (
        not 1 <= target_fps <= 120
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}", line)
        or not actor
    ):
        raise ValueError("FPS, Actor oder Line-ID ungültig")
    indices = [N.index(j) for j in mapping["joints"]]
    if not indices or not mapping["poses"]:
        raise ValueError("Posen und Gelenke erforderlich")

    def relative(data):
        pts = fk(np.array(data["root"]), np.array(data["rotations"]))
        return pts[:, indices] - pts[:, :1]

    names = list(mapping["poses"])
    basis = []
    for name in names:
        ref = mapping["poses"][name]
        src = _resolve_motion_dir(ref["id"])
        validate(src)
        basis.append(relative(read(src / "motion.json"))[ref["frame"]])
    pts = relative(m)
    count = max(1, round(len(pts) * target_fps / m["fps"]))
    if count > 7200:
        raise ValueError("Clip zu lang")
    data = pts[
        np.minimum(
            len(pts) - 1, np.rint(np.arange(count) * m["fps"] / target_fps).astype(int)
        )
    ]
    distances = np.stack(
        [np.linalg.norm(data - b, axis=-1).mean(axis=-1) for b in basis], axis=-1
    )
    keys = []
    last = None
    errors = []
    for row in distances:
        best = int(row.argmin())
        if last is not None and row[last] <= row[best] + 0.015:
            best = last
        if best == last:
            keys[-1]["frames"] += 1
        else:
            keys.append({"pose": names[best], "frames": 1})
        errors.append(float(row[best]))
        last = best
    name = "motion_" + path.name
    return {
        "clips": {name: {"keys": keys, "loop": False}},
        "actions": [
            {
                "id": name,
                "text": read(path / "manifest.json")["title"],
                "kind": "movement",
                "required": True,
            }
        ],
        "events": [
            {
                "at": {"line_id": line, "edge": "start"},
                "channel": "clip",
                "target": actor,
                "value": name,
                "action": name,
            }
        ],
        "review": {
            "mean_distance_m": float(np.mean(errors)),
            "max_distance_m": max(errors),
            "fps": target_fps,
            "status": "needs_review",
        },
    }
