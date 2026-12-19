#!/usr/bin/env python3
"""Rebuild motion.bvh / motion.glb / preview.mp4 when manifests reference missing derived files.

Used after WP13 remote-import paths that committed canonical JSON + manifests but omitted
large derived interchange binaries from git.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np

from motionlib.community import _rebuild_derived
from motionlib.core import file_digests, read, save, validate
from motionlib.tech_validate import validate_package_integrity


def assets_needing_derived(lib: Path) -> list[Path]:
    out: list[Path] = []
    for p in sorted((lib / "assets").glob("*")):
        if not (p / "manifest.json").is_file():
            continue
        pkg = validate_package_integrity(p)
        if pkg.get("package_valid"):
            continue
        err = pkg.get("error") or ""
        if "motion.bvh" in err or "motion.glb" in err or "preview.mp4" in err:
            out.append(p)
    return out


def rebuild_asset(path: Path) -> None:
    motion = read(path / "motion.json")
    root = np.asarray(motion["root"])
    q = np.asarray(motion["rotations"])
    fps = float(motion["fps"])
    _rebuild_derived(path, root, q, fps)
    m = read(path / "manifest.json")
    m["files"] = file_digests(path)
    save(path / "manifest.json", m)
    validate(path)


def main() -> int:
    lib = ROOT / "library"
    todo = assets_needing_derived(lib)
    if not todo:
        print("No assets need derived rebuild.")
        return 0
    print(f"Rebuilding derived files for {len(todo)} asset(s)...")
    for path in todo:
        rebuild_asset(path)
        print(path.name, "ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())