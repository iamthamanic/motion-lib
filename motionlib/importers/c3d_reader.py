"""C3D marker-file reader (optional ezc3d).

Purpose: ACCAD / lab C3D archives → approximate humanoid points via marker labels.
Location: motionlib/importers/c3d_reader.py
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from .base import ClipSpec, ExtractReport
from .bone_map import map_bone_name
from ..rig import N

MARKER_TO_JOINT = {
    "sacrum": "Hips", "pelvis": "Hips", "lasi": "Hips", "rasi": "Hips",
    "c7": "Neck", "clav": "Neck", "lfhd": "Head", "rfhd": "Head", "head": "Head",
    "lsho": "LeftShoulder", "rsho": "RightShoulder",
    "lelb": "LeftForeArm", "relb": "RightForeArm",
    "lwra": "LeftHand", "rwra": "RightHand", "lwri": "LeftHand", "rwri": "RightHand",
    "lhip": "LeftUpLeg", "rhip": "RightUpLeg",
    "lkne": "LeftLeg", "rkne": "RightLeg",
    "lank": "LeftFoot", "rank": "RightFoot",
    "ltoe": "LeftToeBase", "rtoe": "RightToeBase",
}


def read_c3d(path: Path) -> ExtractReport:
    path = Path(path)
    try:
        import ezc3d  # type: ignore
    except ImportError:
        return ExtractReport(
            path, "c3d", [],
            errors=["ezc3d not installed — pip install ezc3d to enable C3D ingest"],
        )
    try:
        c3d = ezc3d.c3d(str(path))
    except Exception as e:
        return ExtractReport(path, "c3d", [], errors=[f"c3d open failed: {e}"])

    points = c3d["data"]["points"]
    labels = [str(x).strip() for x in c3d["parameters"]["POINT"]["LABELS"]["value"]]
    rate = float(c3d["header"]["points"]["frame_rate"] or 100.0)
    n_frames = points.shape[2]
    if n_frames < 2:
        return ExtractReport(path, "c3d", [], errors=["C3D needs ≥2 frames"])

    xyz = points[:3].transpose(2, 1, 0).astype(float)
    finite = xyz[np.isfinite(xyz)]
    scale = 0.001 if finite.size and np.median(np.abs(finite)) > 5 else 1.0
    xyz = xyz * scale

    pts = np.zeros((n_frames, len(N), 3), dtype=float)
    ml_index = {n: i for i, n in enumerate(N)}
    accum = np.zeros_like(pts)
    nacc = np.zeros((n_frames, len(N)))
    for mi, label in enumerate(labels):
        key = label.casefold().replace(":", "").replace("_", "").replace("-", "")
        joint = MARKER_TO_JOINT.get(key) or map_bone_name(label)
        if not joint:
            continue
        ji = ml_index[joint]
        for fi in range(n_frames):
            p = xyz[fi, mi]
            if np.isfinite(p).all():
                accum[fi, ji] += p
                nacc[fi, ji] += 1
    for fi in range(n_frames):
        for ji in range(len(N)):
            if nacc[fi, ji] > 0:
                pts[fi, ji] = accum[fi, ji] / nacc[fi, ji]

    mapped = int((nacc[0] > 0).sum()) if n_frames else 0
    warnings = []
    if mapped < 8:
        warnings.append(f"only {mapped}/20 joints from markers — low coverage")

    clip = ClipSpec(
        name=path.stem, points=pts, fps=rate, source_format="c3d",
        bone_names=labels, meta={"marker_joints": mapped, "unit_scale": scale},
        mapped=True,
    )
    return ExtractReport(path, "c3d", [clip], warnings=warnings)
