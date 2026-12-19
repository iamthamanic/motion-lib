"""Cross-source motion deduplication and family linking.

Purpose: detect identical files, format twins, retargets, speed/mirror variants.
Location: motionlib/dedup.py
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def motion_signature(motion: dict, *, bins: int = 32) -> str:
    root = np.asarray(motion["root"], dtype=float)
    rot = np.asarray(motion["rotations"], dtype=float)
    if len(root) < 2:
        return "short"
    idx = np.linspace(0, len(root) - 1, bins).astype(int)
    r = root[idx]
    r = r - r[0]
    r[:, 0] = np.abs(r[:, 0])
    q = rot[idx].reshape(bins, -1)
    feat = np.concatenate([r.ravel(), np.abs(q).mean(axis=1)])
    return hashlib.sha256(np.round(feat, 3).tobytes()).hexdigest()[:24]


def speed_ratio(a_frames: int, a_fps: float, b_frames: int, b_fps: float) -> float:
    da = a_frames / max(a_fps, 1e-6)
    db = b_frames / max(b_fps, 1e-6)
    if min(da, db) <= 0:
        return 0.0
    return max(da, db) / min(da, db)


def classify_relation(*, file_sha_a: str | None, file_sha_b: str | None,
                      sig_a: str | None, sig_b: str | None,
                      frames_a: int, fps_a: float, frames_b: int, fps_b: float,
                      title_a: str = "", title_b: str = "") -> dict[str, Any]:
    if file_sha_a and file_sha_b and file_sha_a == file_sha_b:
        return {"kind": "identical_file", "keep_both": False, "family": True}
    if sig_a and sig_b and sig_a == sig_b:
        ratio = speed_ratio(frames_a, fps_a, frames_b, fps_b)
        if 0.85 <= ratio <= 1.15:
            return {"kind": "same_motion_different_format", "keep_both": False, "family": True}
        if 1.15 < ratio <= 2.5:
            return {"kind": "speed_variant", "keep_both": True, "family": True}
        return {"kind": "retarget_or_resample", "keep_both": True, "family": True}
    ta, tb = title_a.casefold(), title_b.casefold()
    mirror_tokens = ("mirror", "mirrored", "_l", "_r", "left", "right")
    if sig_a and sig_b and sig_a[:12] == sig_b[:12]:
        if any(t in ta or t in tb for t in mirror_tokens):
            return {"kind": "mirror_variant", "keep_both": True, "family": True}
    return {"kind": "distinct", "keep_both": True, "family": False}


def scan_library(library_root: Path) -> dict[str, Any]:
    library_root = Path(library_root)
    assets_dir = library_root / "assets"
    roots = (
        sorted(assets_dir.glob("*/manifest.json"))
        if assets_dir.is_dir()
        else sorted(library_root.glob("*/manifest.json"))
    )
    entries = []
    by_file_sha: dict[str, list[str]] = {}
    by_sig: dict[str, list[str]] = {}
    for mp in roots:
        path = mp.parent
        man = json.loads(mp.read_text(encoding="utf8"))
        motion_path = path / "motion.json"
        sig = None
        if motion_path.is_file():
            sig = motion_signature(json.loads(motion_path.read_text(encoding="utf8")))
        src_sha = (man.get("source") or {}).get("sha256")
        entry = {
            "id": man["id"], "title": man.get("title"), "source_sha256": src_sha,
            "motion_sig": sig, "frames": man.get("frames"), "fps": man.get("fps"),
            "license": man.get("license"),
            "family_id": (man.get("provenance") or {}).get("family_id"),
        }
        entries.append(entry)
        if src_sha:
            by_file_sha.setdefault(src_sha, []).append(man["id"])
        if sig:
            by_sig.setdefault(sig, []).append(man["id"])
    families = []
    for sha, ids in by_file_sha.items():
        if len(ids) > 1:
            families.append({"kind": "identical_file", "ids": ids, "key": sha})
    for sig, ids in by_sig.items():
        if len(ids) > 1:
            families.append({"kind": "motion_signature", "ids": ids, "key": sig})
    return {
        "schema": "motionlib.dedup/1", "count": len(entries), "entries": entries,
        "families": families,
        "duplicate_file_groups": sum(1 for v in by_file_sha.values() if len(v) > 1),
        "duplicate_sig_groups": sum(1 for v in by_sig.values() if len(v) > 1),
    }


def find_duplicate(*, source_sha256: str | None, motion: dict | None, index: dict[str, Any]) -> dict[str, Any] | None:
    if source_sha256:
        for e in index.get("entries") or []:
            if e.get("source_sha256") == source_sha256:
                return {**e, "match": "identical_file"}
    if motion:
        sig = motion_signature(motion)
        for e in index.get("entries") or []:
            if e.get("motion_sig") == sig:
                return {**e, "match": "motion_signature", "motion_sig": sig}
    return None
