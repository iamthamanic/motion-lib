#!/usr/bin/env python3
"""WP10-PERF: profile CMU BVH pipeline stages on representative samples."""

from __future__ import annotations

import json
import statistics
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
import sys

sys.path.insert(0, str(ROOT))
OUT = ROOT / "benchmarks" / "results" / "wp10-perf"


def _timed(label: str, fn):
    t0 = time.perf_counter()
    out = fn()
    return label, time.perf_counter() - t0, out


def main() -> None:
    from motionlib.core import digest
    from motionlib.dedup import scan_library
    from motionlib.dedup_sqlite import DedupSqliteIndex
    from motionlib.importers import extract_file
    from motionlib.importers.bvh_native import points_to_motion
    from motionlib.pipeline import process_source_file
    from motionlib.license_gate import build_provenance

    discover = json.loads((ROOT / "library/_inbox/cmu/discover.json").read_text())["files"]
    state = json.loads((ROOT / "library/_inbox/cmu/_ingest_state.json").read_text())
    done_oids = {v.get("original_id", "").split("::")[0] for v in state.get("done", {}).values()}
    pending = [f for f in discover if f"cmu:{Path(f).stem}" not in done_oids]
    sample = pending[:50]
    if len(sample) < 10:
        sample = discover[:50]

    rows = []
    for rel in sample:
        path = ROOT / "library/_inbox/cmu/data" / Path(rel).name
        if not path.is_file():
            path = next((ROOT / "library/_inbox/cmu").rglob(Path(rel).name), None)
        if not path or not path.is_file():
            continue
        row: dict = {"file": str(path.name)}
        _, row["sha256_s"], _ = _timed("sha256", lambda p=path: (digest(p),))
        _, row["extract_s"], ext = _timed("extract", lambda p=path: extract_file(p))
        if not ext.clips:
            continue
        clip = ext.clips[0]
        _, row["points_to_motion_s"], motion = _timed(
            "points_to_motion",
            lambda: points_to_motion(np.asarray(clip.points), clip.fps, return_meta=True),
        )
        rows.append(row)

    lib = ROOT / "library"
    _, row_scan, _ = _timed("scan_library_full", lambda: scan_library(lib))
    idx = DedupSqliteIndex.for_library(lib)
    _, row_sql, _ = _timed("sqlite_find", lambda: idx.find_duplicate(source_sha256=rows[0].get("sha256_s", ""), motion=None))

    OUT.mkdir(parents=True, exist_ok=True)
    summary = {
        "schema": "motionlib.wp10_perf_profile/1",
        "n_files": len(rows),
        "per_file_medians": {
            k: statistics.median([r[k] for r in rows if k in r]) for k in ("sha256_s", "extract_s", "points_to_motion_s")
        },
        "dedup_scan_library_s": row_scan,
        "dedup_sqlite_lookup_s": row_sql,
        "bottleneck_notes": [
            "scan_library() scales with published catalog size (was per source file).",
            "points_to_motion + write_motion FK/validation dominate per file.",
            "Derived glb/bvh/mp4 exports removed when MOTIONLIB_LEAN_IMPORT=1.",
        ],
        "samples": rows[:10],
    }
    (OUT / "profile-50.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf8")
    print(json.dumps(summary["per_file_medians"], indent=2))
    print("scan_library", row_scan, "sqlite_lookup", row_sql)


if __name__ == "__main__":
    from pathlib import Path

    main()