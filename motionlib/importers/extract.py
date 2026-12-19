"""Universal extract entry: route by format, return all clips.

Purpose: single API for FBX/BVH/GLB/BLEND/ASF-AMC/C3D/video → ClipSpec list.
Location: motionlib/importers/extract.py
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import numpy as np

from ..core import blender, digest
from .asf_amc import read_asf_amc
from .base import ClipSpec, ExtractReport
from .bvh_native import read_bvh
from .c3d_reader import read_c3d

VIDEO_EXT = {".mp4", ".mov", ".webm", ".mkv", ".avi"}
RIG_EXT = {".fbx", ".glb", ".gltf", ".bvh", ".blend"}
SUPPORTED = VIDEO_EXT | RIG_EXT | {".asf", ".amc", ".c3d"}


def _blender_multi(src: Path) -> ExtractReport:
    warnings: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        out_dir = Path(tmp) / "clips"
        out_dir.mkdir()
        try:
            blender(src, out_dir)
        except ValueError as e:
            single = Path(tmp) / "points.json"
            try:
                blender(src, single)
            except ValueError as e2:
                return ExtractReport(src, src.suffix[1:], [], errors=[str(e), str(e2)])
            data = json.loads(single.read_text())
            pts = np.array(data["points"], dtype=float)
            clip = ClipSpec(
                name=data.get("name") or src.stem, points=pts, fps=float(data["fps"]),
                source_format=src.suffix[1:].lstrip("."), mapped=True,
                meta={"blender": "single-fallback"},
            )
            warnings.append(f"multi-clip failed, used single: {e}")
            return ExtractReport(src, clip.source_format, [clip], warnings=warnings)

        index_path = out_dir / "index.json"
        if not index_path.exists():
            return ExtractReport(src, src.suffix[1:], [], errors=["Blender multi produced no index"])
        index = json.loads(index_path.read_text())
        clips: list[ClipSpec] = []
        for entry in index.get("clips") or []:
            fp = out_dir / entry["file"]
            data = json.loads(fp.read_text())
            clips.append(ClipSpec(
                name=data.get("name") or entry.get("name") or src.stem,
                points=np.array(data["points"], dtype=float),
                fps=float(data["fps"]),
                source_format=src.suffix.lower().lstrip("."),
                mapped=True,
                meta={"armature": data.get("armature"), "blender": "multi"},
            ))
        for err in index.get("errors") or []:
            warnings.append(json.dumps(err))
        if not clips:
            return ExtractReport(src, src.suffix[1:], [], errors=["No clips from Blender"] + warnings)
        return ExtractReport(src, src.suffix.lstrip("."), clips, warnings=warnings)


def extract_file(path: Path, *, companion_asf: Path | None = None, prefer_native_bvh: bool = True) -> ExtractReport:
    path = Path(path)
    if not path.is_file():
        return ExtractReport(path, "?", [], errors=["file not found"])
    ext = path.suffix.lower()
    if ext not in SUPPORTED and ext != ".gltf":
        return ExtractReport(path, ext.lstrip("."), [], errors=[f"unsupported {ext}"])

    if ext == ".bvh":
        if prefer_native_bvh:
            report = read_bvh(path)
            if report.ok:
                return report
            blender_report = _blender_multi(path)
            blender_report.warnings.extend(report.errors + report.warnings)
            blender_report.warnings.append("native BVH failed; used Blender")
            return blender_report
        return _blender_multi(path)

    if ext == ".amc":
        asf = companion_asf
        if asf is None:
            cand = list(path.parent.glob("*.asf"))
            asf = next((c for c in cand if c.stem == path.stem), None) or (cand[0] if len(cand) == 1 else None)
        if asf is None or not Path(asf).is_file():
            return ExtractReport(path, "amc", [], errors=["AMC requires companion ASF (--asf or sidecar)"])
        return read_asf_amc(asf, path)

    if ext == ".asf":
        return ExtractReport(path, "asf", [], errors=["ASF is skeleton-only; pass the .amc motion file"])

    if ext == ".c3d":
        return read_c3d(path)

    if ext in VIDEO_EXT:
        return ExtractReport(
            path, ext.lstrip("."),
            [ClipSpec(name=path.stem, points=None, fps=0, source_format=ext.lstrip("."),
                      meta={"sha256": digest(path), "video": True})],
            warnings=["video deferred to MediaPipe ingest"],
        )

    return _blender_multi(path)
