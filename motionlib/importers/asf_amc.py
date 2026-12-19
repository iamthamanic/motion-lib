"""ASF skeleton + AMC motion reader (CMU classic format).

Purpose: ingest CMU ASF/AMC pairs when BVH archives are unavailable.
Location: motionlib/importers/asf_amc.py
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation as R

from .base import ClipSpec, ExtractReport
from .bone_map import build_index_map, coverage
from ..rig import N


def _parse_asf(path: Path) -> dict:
    text = path.read_text(encoding="utf8", errors="replace")
    bones: dict[str, dict] = {}
    order: list[str] = []
    current = None
    in_bonedata = False
    in_hierarchy = False
    parents: dict[str, str | None] = {"root": None}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        low = line.lower()
        if low.startswith(":bonedata"):
            in_bonedata = True
            in_hierarchy = False
            continue
        if low.startswith(":hierarchy"):
            in_bonedata = False
            in_hierarchy = True
            continue
        if low.startswith(":") and not low.startswith(":begin"):
            in_bonedata = low.startswith(":bonedata")
            in_hierarchy = low.startswith(":hierarchy")
            continue
        if in_bonedata:
            if low.startswith("begin"):
                current = {}
            elif low.startswith("end") and current is not None:
                name = current.get("name")
                if name:
                    bones[name] = current
                    order.append(name)
                current = None
            elif current is not None:
                parts = line.split()
                key = parts[0].lower()
                if key == "name":
                    current["name"] = parts[1]
                elif key == "direction":
                    current["direction"] = np.array(
                        [float(parts[1]), float(parts[2]), float(parts[3])]
                    )
                elif key == "length":
                    current["length"] = float(parts[1])
                elif key == "axis":
                    current["axis"] = parts[1:4]
                    current["axis_order"] = parts[4] if len(parts) > 4 else "XYZ"
                elif key == "dof":
                    current["dof"] = parts[1:]
        elif in_hierarchy:
            if low in ("begin", "end"):
                continue
            parts = line.split()
            parent = parts[0]
            for child in parts[1:]:
                parents[child] = "root" if parent == "root" else parent
    return {"bones": bones, "order": order, "parents": parents}


def _parse_amc(path: Path) -> tuple[float, list[dict[str, list[float]]]]:
    text = path.read_text(encoding="utf8", errors="replace")
    frames: list[dict[str, list[float]]] = []
    current: dict[str, list[float]] | None = None
    fps = 120.0
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith(":"):
            if line.lower().startswith(":samples-per-second"):
                try:
                    fps = float(line.split()[-1])
                except ValueError:
                    pass
            continue
        if line.isdigit():
            if current is not None:
                frames.append(current)
            current = {}
            continue
        if current is None:
            continue
        parts = line.split()
        current[parts[0]] = [float(x) for x in parts[1:]]
    if current is not None:
        frames.append(current)
    return fps, frames


def read_asf_amc(asf: Path, amc: Path, *, unit_scale: float = 0.0254) -> ExtractReport:
    asf, amc = Path(asf), Path(amc)
    skel = _parse_asf(asf)
    fps, frames = _parse_amc(amc)
    warnings: list[str] = []
    if len(frames) < 2:
        return ExtractReport(amc, "asf_amc", [], errors=["AMC needs ≥2 frames"])

    bone_names = ["root"] + skel["order"]
    cov = coverage(bone_names)
    index_map = build_index_map(bone_names)
    if not cov["ok"]:
        warnings.append(f"incomplete ASF map missing={cov['missing']}")

    rest_offset = {"root": np.zeros(3)}
    for name in skel["order"]:
        b = skel["bones"][name]
        direction = b.get("direction", np.array([0.0, 1.0, 0.0]))
        length = float(b.get("length", 0.0))
        rest_offset[name] = direction * length * unit_scale

    pts = np.zeros((len(frames), len(N), 3), dtype=float)
    for fi, fr in enumerate(frames):
        world: dict[str, np.ndarray] = {}
        root_vals = fr.get("root") or fr.get("Root") or [0, 0, 0, 0, 0, 0]
        world["root"] = np.array(root_vals[:3]) * unit_scale if len(root_vals) >= 3 else np.zeros(3)
        root_rot = R.identity()
        if len(root_vals) >= 6:
            root_rot = R.from_euler("XYZ", root_vals[3:6], degrees=True)
        rotations = {"root": root_rot}
        for name in skel["order"]:
            parent = skel["parents"].get(name) or "root"
            b = skel["bones"][name]
            dof = b.get("dof") or []
            vals = fr.get(name) or [0.0] * len(dof)
            axes = "".join(d[0].upper() for d in dof) or "XYZ"
            local = (
                R.from_euler(axes, vals[: len(axes)], degrees=True)
                if dof
                else R.identity()
            )
            rotations[name] = rotations.get(parent, R.identity()) * local
            world[name] = world.get(parent, world["root"]) + rotations.get(
                parent, R.identity()
            ).apply(rest_offset[name])

        name_list = bone_names
        for src_i, dst_i in index_map.items():
            n = name_list[src_i]
            if n in world:
                pts[fi, dst_i] = world[n]
        if np.any(pts[fi, 0] == 0) and "root" in world:
            pts[fi, 0] = world["root"]

    clip = ClipSpec(
        name=amc.stem,
        points=pts,
        fps=float(fps),
        source_format="asf_amc",
        bone_names=bone_names,
        meta={"coverage": cov, "asf": str(asf), "unit_scale": unit_scale},
        mapped=True,
    )
    return ExtractReport(amc, "asf_amc", [clip], warnings=warnings)
