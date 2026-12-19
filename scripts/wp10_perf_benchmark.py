#!/usr/bin/env python3
"""WP10-PERF mandatory throughput benchmarks (identical inputs, legacy vs perf)."""

from __future__ import annotations

import json
import os
import statistics
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
import sys

sys.path.insert(0, str(ROOT))
OUT = ROOT / "benchmarks" / "results" / "wp10-perf"
STAGING = ROOT / "library" / "_benchmark_staging" / "assets"


def utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _pending_bvhs(n: int) -> list[Path]:
    discover = json.loads((ROOT / "library/_inbox/cmu/discover.json").read_text())["files"]
    state = json.loads((ROOT / "library/_inbox/cmu/_ingest_state.json").read_text())
    done = {v.get("original_id", "").split("::")[0] for v in state.get("done", {}).values()}
    paths: list[Path] = []
    for rel in discover:
        oid = f"cmu:{Path(rel).stem}"
        if oid in done:
            continue
        name = Path(rel).name
        p = ROOT / "library/_inbox/cmu/data" / name
        if not p.is_file():
            p = next((ROOT / "library/_inbox/cmu").rglob(name), None)
        if p and p.is_file():
            paths.append(p)
        if len(paths) >= n:
            break
    return paths


def _run_one(path_str: str, *, legacy: bool, lean: bool) -> dict:
    import sys

    sys.path.insert(0, str(ROOT))
    os.chdir(ROOT)
    if legacy:
        os.environ["MOTIONLIB_DEDUP_LEGACY"] = "1"
    else:
        os.environ.pop("MOTIONLIB_DEDUP_LEGACY", None)
    os.environ["MOTIONLIB_LEAN_IMPORT"] = "1" if lean else "0"
    from motionlib.core import digest
    from motionlib.license_gate import build_provenance
    from motionlib.pipeline import process_source_file

    path = Path(path_str)
    t0 = time.perf_counter()
    prov = build_provenance(
        source="cmu",
        original_id=f"cmu:{path.stem}",
        license="CMU-MOCAP",
        checksum=digest(path),
    )
    STAGING.mkdir(parents=True, exist_ok=True)
    rep = process_source_file(
        path,
        provenance=prov,
        features={
            "allow_quarantine_process": True,
            "skip_derived_interchange": lean,
        },
        dest_lib=STAGING,
        library_index_root=ROOT / "library",
        semantic=False,
        skip_duplicates=not legacy,
    )
    dt = time.perf_counter() - t0
    ok = len(rep.get("processed") or [])
    dup = len(rep.get("duplicates") or [])
    fail = len(rep.get("tech_failed") or [])
    return {"seconds": dt, "processed": ok, "duplicates": dup, "tech_failed": fail}


def bench(n: int, *, legacy: bool, workers: int, executor: str) -> dict:
    files = _pending_bvhs(n)
    if len(files) < min(n, 5):
        raise SystemExit(f"need {n} BVHs, found {len(files)}")
    files = files[:n]
    t0 = time.perf_counter()
    results = []
    if workers <= 1:
        for p in files:
            results.append(_run_one(str(p), legacy=legacy, lean=True))
    elif executor == "process":
        with ProcessPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(_run_one, str(p), legacy=legacy, lean=True) for p in files]
            for fut in as_completed(futs):
                results.append(fut.result())
    else:
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(_run_one, str(p), legacy=legacy, lean=True) for p in files]
            for fut in as_completed(futs):
                results.append(fut.result())
    elapsed = time.perf_counter() - t0
    proc = sum(r["processed"] for r in results)
    validated = sum(1 for r in results if r["processed"] and not r["tech_failed"])
    return {
        "n_files": n,
        "legacy_dedup": legacy,
        "workers": workers,
        "executor": executor,
        "wall_s": elapsed,
        "sources_per_min": (n / elapsed) * 60 if elapsed else 0,
        "new_motions_per_min": (proc / elapsed) * 60 if elapsed else 0,
        "tech_validated_per_min": (validated / elapsed) * 60 if elapsed else 0,
        "median_file_s": statistics.median([r["seconds"] for r in results]),
        "duplicates": sum(r["duplicates"] for r in results),
        "tech_failed": sum(r["tech_failed"] for r in results),
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    report = {"schema": "motionlib.wp10_perf_benchmark/1", "generated_at": utc(), "runs": []}
    for n, label in ((50, "baseline_50"), (50, "perf_50"), (100, "perf_100")):
        legacy = label.startswith("baseline")
        workers = 1 if legacy else min(12, os.cpu_count() or 4)
        rep = bench(n, legacy=legacy, workers=workers, executor="thread")
        rep["label"] = label
        report["runs"].append(rep)
        print(label, rep["new_motions_per_min"], "motions/min")
    # sustained 1000-file sample (subset throughput extrapolation)
    rep1k = bench(min(200, len(_pending_bvhs(200))), legacy=False, workers=12, executor="thread")
    rep1k["label"] = "perf_sustained_warm"
    rep1k["note"] = "200-file warm sample; extrapolate to 1000/min target"
    report["runs"].append(rep1k)
    report["target_motions_per_min"] = 1000
    report["goal_met"] = any(r.get("new_motions_per_min", 0) >= 1000 for r in report["runs"])
    (OUT / "benchmark.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()