"""Full motion asset layout helpers (character-independent packages).

library/assets/<motion-id>/
  motion.json, hands.json, face.json, contacts.json
  reference.json, validation.json, manifest.json
  storypipe-hook.json
  keyframes/001.webp …
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from .core import file_digests, read, save, validate

ASSET_SCHEMA = "motionlib.asset/1"

REQUIRED_JSON = ("motion.json", "contacts.json", "validation.json", "manifest.json")
OPTIONAL_JSON = (
    "hands.json",
    "face.json",
    "reference.json",
    "storypipe-hook.json",
    "observations.json",
)


def ensure_layout(path: Path) -> Path:
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    (path / "keyframes").mkdir(exist_ok=True)
    return path


def write_reference(
    path: Path,
    tracks: list[dict] | None,
    *,
    fps: float,
    image_size: tuple[int, int] | None = None,
) -> dict[str, Any] | None:
    """Map per-frame observations → reference.json with confidence + timestamps."""
    if not tracks:
        return None
    frames = []
    for i, fr in enumerate(tracks):
        t_ms = fr.get("t_ms")
        if t_ms is None:
            t_ms = int(round(1000.0 * i / max(fps, 1e-6)))
        pose = fr.get("pose") or []
        joints = {}
        for j, row in enumerate(pose):
            if not isinstance(row, (list, tuple)) or len(row) < 3:
                continue
            conf = float(row[3]) if len(row) > 3 else float(fr.get("visibility") or 0)
            joints[str(j)] = {
                "xyz": [float(row[0]), float(row[1]), float(row[2])],
                "confidence": conf,
            }
        frames.append(
            {
                "frame": i,
                "t_ms": int(t_ms),
                "joints": joints,
                "visibility": fr.get("visibility"),
                "missing": "pose" not in fr,
            }
        )
    ref = {
        "version": "0.1",
        "schema": "motionlib.reference/1",
        "fps": fps,
        "image_size": list(image_size) if image_size else None,
        "frames": frames,
        "note": "Character-independent joint references; confidence from detector visibility.",
    }
    save(path / "reference.json", ref)
    return ref


def extract_keyframes(
    video: Path,
    out_dir: Path,
    *,
    max_frames: int = 24,
    every_n: int | None = None,
) -> list[str]:
    """Extract original keyframe stills (webp) for visual comparison. Rights must be OK."""
    import cv2

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise ValueError("Video nicht lesbar")
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    step = every_n or max(1, total // max(1, max_frames)) if total else 8
    written: list[str] = []
    idx = 0
    saved = 0
    while saved < max_frames:
        ok, frame = cap.read()
        if not ok:
            break
        if idx % step == 0:
            name = f"{saved + 1:03d}.webp"
            dest = out_dir / name
            cv2.imwrite(str(dest), frame, [int(cv2.IMWRITE_WEBP_QUALITY), 90])
            written.append(name)
            saved += 1
        idx += 1
    cap.release()
    return written


def keyframe_map(reference: dict | None, keyframe_names: list[str], fps: float) -> dict:
    """Map keyframes ↔ reference ↔ motion frame indices."""
    mapping = []
    n_ref = len((reference or {}).get("frames") or [])
    for i, name in enumerate(keyframe_names):
        # Uniform mapping across timeline
        frame_i = int(round(i * max(n_ref - 1, 0) / max(len(keyframe_names) - 1, 1))) if keyframe_names else 0
        t_ms = int(round(1000.0 * frame_i / max(fps, 1e-6)))
        mapping.append(
            {
                "keyframe": name,
                "motion_frame": frame_i,
                "reference_frame": frame_i,
                "t_ms": t_ms,
            }
        )
    return {"version": "0.1", "map": mapping}


def refresh_manifest_files(path: Path) -> dict:
    m = read(path / "manifest.json")
    m["files"] = file_digests(path)
    # Exclude keyframes directory contents from flat files dict — list as prefix entries
    kf = path / "keyframes"
    if kf.is_dir():
        for f in sorted(kf.iterdir()):
            if f.is_file():
                m["files"][f"keyframes/{f.name}"] = __import__("hashlib").sha256(
                    f.read_bytes()
                ).hexdigest()
    # Still never include manifest itself
    m["files"].pop("manifest.json", None)
    save(path / "manifest.json", m)
    return m


def package_metadata(
    *,
    title: str,
    tags: list[str],
    source: dict,
    license: str = "unreviewed",
    process_version: str = "1.0.1",
    schema_version: str = "0.1",
) -> dict[str, Any]:
    return {
        "title": title,
        "tags": tags,
        "source": source,
        "license": license,
        "process_version": process_version,
        "schema": ASSET_SCHEMA,
        "version": schema_version,
        "character_independent": True,
        "provenance": {
            "pipeline": "motionlib",
            "process_version": process_version,
        },
    }


def validate_asset(path: Path) -> dict:
    """Validate layout + checksums; mark missing optional channels explicitly."""
    path = Path(path)
    report = validate(path)
    missing_optional = [n for n in OPTIONAL_JSON if not (path / n).exists()]
    return {
        "quality": report,
        "missing_optional": missing_optional,
        "has_keyframes": (path / "keyframes").is_dir()
        and any((path / "keyframes").iterdir()),
    }
