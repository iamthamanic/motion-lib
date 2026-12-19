#!/usr/bin/env python3
"""Offline sweep of MP/MixSTE/MB-81 ensemble weights vs Pose2Sim LOO DLT.

Uses SpatialAdapter (RTMPose coco17 + adaptive lift) like quality ingest, then
ensemble_multi — proxy for full FK pipeline. Thresholds unchanged.
Location: benchmarks/runners/.
"""

from __future__ import annotations

import contextlib
import json
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from motionlib.adapters.spatial_adapter import SpatialBackend  # noqa: E402
from motionlib.motionbert_lift import available_lifters, ensemble_multi, lift_coco17_sequence  # noqa: E402
from motionlib.multiview import cameras  # noqa: E402
from real_benchmark import dlt, reference  # noqa: E402

BODY = [5, 9, 6, 10, 7, 11, 12, 16, 13, 17, 14, 18]
FOLDER = Path.home() / ".motionlib" / "benchmark"
OUT = ROOT / "benchmarks" / "results" / "mono-ensemble-weight-sweep.json"


def center(a: np.ndarray) -> np.ndarray:
    return a - a[..., 6:8, :].mean(-2, keepdims=True)


def mpjpe_mm(pred: np.ndarray, gt: np.ndarray) -> float:
    e = np.linalg.norm(center(pred) - center(gt), axis=-1) * 1000
    return float(e.mean())


def extract_cam(path: Path):
    """Return (observed F×20×3, coco17 F×17×2, wh) via SpatialBackend."""
    backend = SpatialBackend()
    backend.open({})
    cap = cv2.VideoCapture(str(path))
    worlds, cocos, planar, wh = [], [], [], None
    n = 0
    while n < 100:
        ok, img = cap.read()
        if not ok:
            break
        if n % 2:
            n += 1
            continue
        if max(img.shape) > 960:
            s = 960 / max(img.shape)
            img = cv2.resize(img, None, fx=s, fy=s)
        h, w = img.shape[:2]
        wh = (w, h)
        stamp = int(n * 1000 / max(cap.get(cv2.CAP_PROP_FPS), 1))
        res = backend.estimate(img, stamp, {})
        n += 1
        if res is None or res.meta.get("coco17") is None:
            worlds.append(None)
            cocos.append(None)
            planar.append(1.0)
            continue
        worlds.append(np.asarray(res.points, float))
        cocos.append(np.asarray(res.meta["coco17"], float))
        planar.append(float(res.meta.get("planar_weight") or 0.0))
    cap.release()
    backend.close()
    return worlds, cocos, planar, wh


def main() -> int:
    files = [FOLDER / f"cam0{i}.mp4" for i in range(1, 5)]
    for f in files:
        if not f.exists():
            print(f"missing {f}", file=sys.stderr)
            return 1
    qca = FOLDER / "qca"
    weights_zip = FOLDER / "rt.zip"
    cal = cameras(qca)
    with contextlib.redirect_stdout(sys.stderr):
        xy = reference(files, weights_zip)
    gts = []
    for i in range(4):
        others = [j for j in range(4) if j != i]
        gts.append(dlt(cal, xy, others) @ cal[i][2].T)
    gts = np.asarray(gts)

    lifters = available_lifters()
    print("lifters", [p.name for p in lifters], file=sys.stderr)
    if len(lifters) < 2:
        print("need MixSTE + MB for multi-ensemble sweep", file=sys.stderr)
        return 1

    candidates = [
        [0.45, 0.275, 0.275],
        [0.40, 0.30, 0.30],
        [0.35, 0.325, 0.325],
        [0.50, 0.25, 0.25],
        [0.40, 0.40, 0.20],
        [0.40, 0.20, 0.40],
        [0.30, 0.40, 0.30],
        [0.30, 0.35, 0.35],
        [0.55, 0.225, 0.225],
        [0.25, 0.40, 0.35],
        [0.20, 0.45, 0.35],
        [0.45, 0.40, 0.15],
    ]

    per_cam_cache = []
    for ci, path in enumerate(files):
        print(f"extract cam{ci+1}", file=sys.stderr)
        worlds, cocos, planar, wh = extract_cam(path)
        if any(w is None or c is None for w, c in zip(worlds, cocos)):
            print(f"cam{ci+1}: missing frames", file=sys.stderr)
            return 1
        mean_planar = float(np.mean(planar))
        print(f"  mean_planar={mean_planar:.3f}", file=sys.stderr)
        mp_arr = np.asarray(worlds, float)
        coco_arr = np.asarray(cocos, float)
        placed = []
        for path_onnx in lifters:
            mb = lift_coco17_sequence(
                coco_arr, float(wh[0]), float(wh[1]), onnx_path=path_onnx
            )
            if mb is None or len(mb) != len(mp_arr):
                print(f"lift failed {path_onnx.name}", file=sys.stderr)
                return 1
            placed.append(mb - mb[:, 0:1] + mp_arr[:, 0:1])
        per_cam_cache.append(
            {
                "mp": mp_arr,
                "placed": placed,
                "gt": gts[ci][: len(mp_arr)],
                "mean_planar": mean_planar,
            }
        )

    rows = []
    best = None
    for w in candidates:
        cam_means = []
        for cache in per_cam_cache:
            # Ensemble only when pipeline would (mean_planar < 0.15)
            if cache["mean_planar"] < 0.15:
                blended = ensemble_multi(cache["mp"], cache["placed"], weights=w)
            else:
                blended = cache["mp"]
            cam_means.append(mpjpe_mm(blended[:, BODY], cache["gt"]))
        avg = float(np.mean(cam_means))
        row = {"weights": w, "per_cam_mm": cam_means, "average_mm": avg}
        rows.append(row)
        if best is None or avg < best["average_mm"]:
            best = row
        print(f"w={w} avg={avg:.2f} cams={[round(x, 2) for x in cam_means]}", flush=True)

    baseline = next(r for r in rows if r["weights"] == [0.45, 0.275, 0.275])
    out = {
        "protocol": "hip-relative MPJPE on BODY after SpatialAdapter + ensemble_multi (no FK)",
        "note": "Offline proxy — full ingest+FK may differ; used for relative weight ranking",
        "lifters": [p.name for p in lifters],
        "baseline_default_weights": baseline,
        "best": best,
        "delta_vs_baseline_mm": float(best["average_mm"] - baseline["average_mm"]),
        "all": rows,
        "thresholds_unchanged": {"real_mono_mpjpe_mm": 50.0},
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {"best": best, "delta_vs_baseline_mm": out["delta_vs_baseline_mm"]},
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
