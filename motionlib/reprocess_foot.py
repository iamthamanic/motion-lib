"""Re-apply foot/ground IK to existing library packages (video ingest)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

import numpy as np

from .contacts import foot_ground_contacts
from .core import LIB, read, write_motion
from .ik import correct_foot_ground
from .rig import N, fk


def _is_video_ingest(manifest: dict[str, Any]) -> bool:
    kind = (manifest.get("source") or {}).get("kind", "")
    return kind in {"mp4", "mov", "webm", "mkv", "avi"}


def reprocess_item(
    item_dir: Path,
    *,
    progress: Callable[[float], None] | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Run foot-ground IK on one library folder; refresh motion.json + previews."""
    item_dir = Path(item_dir)
    progress = progress or (lambda _: None)
    m = read(item_dir / "manifest.json")
    if not _is_video_ingest(m):
        return dict(id=m["id"], skipped=True, reason="not_video_ingest")
    motion = read(item_dir / "motion.json")
    if motion.get("names") != N:
        return dict(id=m["id"], skipped=True, reason="non_standard_rig")
    root = np.asarray(motion["root"], float)
    q = np.asarray(motion["rotations"], float)
    offsets = np.asarray(motion["offsets"], float)
    fps = float(motion["fps"])
    progress(0.2)
    pts = fk(root, q, offsets)
    contacts = foot_ground_contacts(pts, fps)
    root, q, foot_meta = correct_foot_ground(root, q, contacts, fps, offsets)
    progress(0.55)
    if dry_run:
        return dict(id=m["id"], dry_run=True, foot_ground_ik=foot_meta)
    tracks = None
    obs = item_dir / "observations.json"
    if obs.is_file():
        tracks = read(obs)
    source = dict(m.get("source") or {})
    source["foot_ground_ik"] = foot_meta
    source["foot_ground_reprocess"] = True
    feats = dict((source.get("features") or {}))
    feats["foot_ground_ik"] = False
    feats.setdefault("mode", m.get("mode") or "quality")
    image_size = None
    ref = item_dir / "reference.json"
    if ref.is_file():
        refj = read(ref)
        if refj.get("width") and refj.get("height"):
            image_size = (int(refj["width"]), int(refj["height"]))
    progress(0.7)
    out = write_motion(
        item_dir,
        m.get("title") or item_dir.name,
        root,
        q,
        fps,
        source,
        tracks,
        tags=m.get("tags") or [],
        features=feats,
        image_size=image_size,
        offsets=offsets,
    )
    progress(1.0)
    return dict(id=out["id"], foot_ground_ik=foot_meta, quality=out.get("quality"))


def reprocess_library(
    root: Path | None = None,
    *,
    dry_run: bool = False,
    limit: int | None = None,
) -> dict[str, Any]:
    """Reprocess all video-ingest assets under `root` (default ~/.motionlib/library)."""
    root = Path(root or LIB)
    results: list[dict[str, Any]] = []
    manifests = sorted(root.glob("*/manifest.json"), key=lambda p: p.stat().st_mtime)
    if limit:
        manifests = manifests[:limit]
    for mf in manifests:
        try:
            results.append(reprocess_item(mf.parent, dry_run=dry_run))
        except Exception as e:
            results.append(dict(id=mf.parent.name, error=str(e)))
    ok = [r for r in results if not r.get("skipped") and not r.get("error")]
    return dict(
        root=str(root),
        dry_run=dry_run,
        total=len(results),
        updated=len(ok),
        results=results,
    )


def main():
    import argparse

    p = argparse.ArgumentParser(description="Re-apply foot/ground IK to library video clips")
    p.add_argument("--library", type=Path, default=LIB)
    p.add_argument("--id", help="Single 12-char asset id")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--limit", type=int)
    p.add_argument("--report", type=Path, help="Write JSON summary")
    args = p.parse_args()
    if args.id:
        out = reprocess_item(args.library / args.id, dry_run=args.dry_run)
    else:
        out = reprocess_library(args.library, dry_run=args.dry_run, limit=args.limit)
    raw = json.dumps(out, ensure_ascii=False, indent=2)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(raw, encoding="utf8")
    print(raw)


if __name__ == "__main__":
    main()