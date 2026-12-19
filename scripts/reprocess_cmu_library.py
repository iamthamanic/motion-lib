#!/usr/bin/env python3
"""Re-import CMU library assets with normalized BVH pipeline (WP01).

Downloads source BVH from una-dinosauria/cmu-mocap, re-fits timeline to the
asset's frame count, rewrites motion/validation in place, rebuilds catalog report.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
import tempfile
import urllib.request
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from motionlib.catalog import write_index
from motionlib.core import file_digests, read, save, validate, write_motion
from motionlib.importers.bvh_native import read_bvh, points_to_motion
from motionlib.pipeline import _fit_timeline

RAW = "https://raw.githubusercontent.com/una-dinosauria/cmu-mocap/master"


def clip_to_relpath(clip_name: str) -> str:
    digits = re.match(r"^(\d+)_", clip_name)
    if not digits:
        raise ValueError(f"bad clip name {clip_name}")
    subj = int(digits.group(1))
    return f"data/{subj:03d}/{clip_name}.bvh"


def download_bvh(rel: str, cache: Path) -> Path:
    cache.mkdir(parents=True, exist_ok=True)
    dest = cache / rel.replace("/", "__")
    if not dest.is_file():
        url = f"{RAW}/{rel}"
        req = urllib.request.Request(url, headers={"User-Agent": "MotionLibReprocess/1.0"})
        with urllib.request.urlopen(req, timeout=120) as r:
            dest.write_bytes(r.read())
    return dest


def pick_segment(points: np.ndarray, fps: float, *, target_frames: int) -> np.ndarray:
    segments, _ = _fit_timeline(points, fps)
    for seg, _, a, b in segments:
        if len(seg) == target_frames:
            return np.asarray(seg, float)
    # close enough: take first segment and resample index-wise
    seg = np.asarray(segments[0][0], float)
    if len(seg) == target_frames:
        return seg
    idx = np.linspace(0, len(seg) - 1, target_frames).round().astype(int)
    return seg[idx]


def reprocess_asset(asset_dir: Path, cache: Path, *, fast: bool = True) -> dict:
    man = read(asset_dir / "manifest.json")
    prov = man.get("provenance") or man.get("source", {}).get("provenance") or {}
    clip = prov.get("clip_name") or (prov.get("original_id") or "").split("::")[-1]
    if not clip:
        return {"id": man["id"], "error": "no clip_name"}
    rel = clip_to_relpath(clip)
    bvh_path = download_bvh(rel, cache)
    report = read_bvh(bvh_path)
    if not report.clips:
        return {"id": man["id"], "error": report.errors}
    clip0 = report.clips[0]
    target = int(man["frames"])
    pts = pick_segment(np.asarray(clip0.points), clip0.fps, target_frames=target)
    root, q, offsets, import_meta = points_to_motion(pts, man["fps"], return_meta=True)
    source = man.get("source") or {}
    import motionlib.core as core

    noop_video = None
    if fast:
        noop_video = core.frames_video
        core.frames_video = lambda *_a, **_k: None
    with tempfile.TemporaryDirectory(dir=asset_dir.parent) as t:
        tmp = Path(t) / "work"
        tmp.mkdir()
        if fast and (asset_dir / "preview.mp4").is_file():
            shutil.copy(asset_dir / "preview.mp4", tmp / "preview.mp4")
        write_motion(
            tmp,
            man.get("title") or man["id"],
            root,
            q,
            float(man["fps"]),
            source,
            tags=list(man.get("tags") or []),
            offsets=offsets,
            import_meta=import_meta,
        )
        new_man = read(tmp / "manifest.json")
        for key in ("id", "license", "credit", "provenance", "publication", "tags", "source"):
            if key in man:
                new_man[key] = man[key]
        new_man["quality"] = read(tmp / "validation.json")
        # Replace derived files
        for name in (
            "motion.json",
            "motion.glb",
            "motion.bvh",
            "validation.json",
            "contacts.json",
        ):
            src = tmp / name
            if src.is_file():
                (asset_dir / name).write_bytes(src.read_bytes())
        preview = tmp / "preview.mp4"
        if preview.is_file():
            (asset_dir / "preview.mp4").write_bytes(preview.read_bytes())
        new_man["files"] = file_digests(asset_dir)
        if (asset_dir / "storypipe-hook.json").exists():
            new_man["files"]["storypipe-hook.json"] = file_digests(asset_dir).get(
                "storypipe-hook.json"
            )
        save(asset_dir / "manifest.json", new_man)
        validate(asset_dir)
    if noop_video is not None:
        core.frames_video = noop_video
        # Keep existing preview if batch skipped encode
        prev = asset_dir / "preview.mp4"
        if prev.is_file():
            pass
    v = read(asset_dir / "validation.json")
    return {
        "id": man["id"],
        "clip": clip,
        "status": v.get("status"),
        "jump_count": v.get("jump_count"),
        "below_floor": len(v.get("below_floor") or []),
        "import": v.get("import"),
        "fk_max_error_m": v.get("fk_max_error_m"),
    }


def main() -> int:
    lib = ROOT / "library"
    assets = sorted((lib / "assets").glob("*"))
    cache = lib / "_reprocess_cache"
    rows = []
    before = {"jump": 0, "below": 0, "n": 0}
    after = {
        "jump": 0,
        "below": 0,
        "tech_ok": 0,
        "fail_status": 0,
        "n": 0,
    }
    for d in assets:
        man_path = d / "manifest.json"
        if not man_path.is_file():
            continue
        man = read(man_path)
        if (man.get("source") or {}).get("dataset") != "cmu":
            continue
        before["n"] += 1
        v0 = read(d / "validation.json")
        if int(v0.get("jump_count") or 0) > 0:
            before["jump"] += 1
        if v0.get("below_floor"):
            before["below"] += 1
        if (
            v0.get("status") == "TECHNICALLY_VALIDATED"
            and int(v0.get("jump_count") or 0) == 0
            and not (v0.get("below_floor") or [])
            and (v0.get("import") or {}).get("import_normalize") == "v1"
        ):
            after["n"] += 1
            after["tech_ok"] += 1
            rows.append({"id": d.name, "skipped": "already_technically_validated"})
            continue
        try:
            row = reprocess_asset(d, cache)
            rows.append(row)
            after["n"] += 1
            jc = int(row.get("jump_count") or 0)
            if jc > 0:
                after["jump"] += 1
            if int(row.get("below_floor") or 0) == 0:
                after["below"] += 1
            if row.get("status") == "TECHNICALLY_VALIDATED":
                after["tech_ok"] += 1
            elif row.get("status") == "FAIL":
                after["fail_status"] += 1
        except Exception as e:
            rows.append({"id": d.name, "error": str(e)})
    report = {
        "schema": "motionlib.cmu_reprocess/1",
        "before": before,
        "after": after,
        "assets": rows,
    }
    out = lib / "reports" / "cmu-reprocess-wp01.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    write_index(lib)
    print(json.dumps({"report": str(out), "before": before, "after": after}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())