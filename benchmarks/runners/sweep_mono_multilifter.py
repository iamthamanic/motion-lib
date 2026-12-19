#!/usr/bin/env python3
"""Offline multi-lifter mono MPJPE sweep vs Pose2Sim LOO DLT (hip-relative).

Tests individual free ONNX lifters, ensembles, axis sign flips, and simple
per-joint MP-vs-lift blending. Proxy without FK — relative ranking only.
Thresholds unchanged. Location: benchmarks/runners/.
"""

from __future__ import annotations

import contextlib
import itertools
import json
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from motionlib.adapters.spatial_adapter import SpatialBackend  # noqa: E402
from motionlib.motionbert_lift import (  # noqa: E402
    available_lifters,
    ensemble_multi,
    lift_coco17_sequence,
)
from motionlib.multiview import cameras  # noqa: E402
from real_benchmark import dlt, reference  # noqa: E402

BODY = [5, 9, 6, 10, 7, 11, 12, 16, 13, 17, 14, 18]
FOLDER = Path.home() / ".motionlib" / "benchmark"
OUT = ROOT / "benchmarks" / "results" / "mono-multilifter-sweep.json"


def center(a: np.ndarray) -> np.ndarray:
    return a - a[..., 6:8, :].mean(-2, keepdims=True)


def mpjpe_mm(pred: np.ndarray, gt: np.ndarray) -> float:
    e = np.linalg.norm(center(pred) - center(gt), axis=-1) * 1000
    return float(e.mean())


def extract_cam(path: Path):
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


def apply_axis(pts: np.ndarray, signs: tuple[float, float, float]) -> np.ndarray:
    """Flip XYZ signs then re-center hips (index 0)."""
    out = pts * np.asarray(signs, float)
    return out - out[:, 0:1, :]


def score_all_cams(per_cam, builder) -> tuple[float, list[float]]:
    means = []
    for cache in per_cam:
        pred = builder(cache)
        means.append(mpjpe_mm(pred[:, BODY], cache["gt"]))
    return float(np.mean(means)), means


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

    lifters = available_lifters(include_all=True)
    print("lifters", [p.name for p in lifters], file=sys.stderr)
    if not lifters:
        print("no lifters found", file=sys.stderr)
        return 1

    per_cam = []
    for ci, path in enumerate(files):
        print(f"extract+lift cam{ci+1}", file=sys.stderr)
        worlds, cocos, planar, wh = extract_cam(path)
        if any(w is None or c is None for w, c in zip(worlds, cocos)):
            print(f"cam{ci+1}: missing frames", file=sys.stderr)
            return 1
        mp_arr = np.asarray(worlds, float)
        coco_arr = np.asarray(cocos, float)
        placed = {}
        for path_onnx in lifters:
            print(f"  lift {path_onnx.name}", file=sys.stderr)
            mb = lift_coco17_sequence(
                coco_arr, float(wh[0]), float(wh[1]), onnx_path=path_onnx
            )
            if mb is None or len(mb) != len(mp_arr):
                print(f"  FAILED {path_onnx.name}", file=sys.stderr)
                continue
            # Store hip-relative; translate to MP hip for ensemble later.
            placed[path_onnx.name] = mb - mb[:, 0:1]
        per_cam.append(
            {
                "mp": mp_arr,
                "placed": placed,
                "gt": gts[ci][: len(mp_arr)],
                "mean_planar": float(np.mean(planar)),
            }
        )

    rows: list[dict] = []

    # 1) MP only
    avg, cams = score_all_cams(per_cam, lambda c: c["mp"])
    rows.append({"name": "mp_only", "average_mm": avg, "per_cam_mm": cams})
    print(f"mp_only {avg:.2f}", flush=True)

    # 2) Each lifter alone (Kabsch-aligned to MP via ensemble_multi weight 0/1)
    for name in sorted({k for c in per_cam for k in c["placed"]}):
        def builder(cache, n=name):
            lift = cache["placed"][n] + cache["mp"][:, 0:1]
            return ensemble_multi(cache["mp"], [lift], weights=[0.0, 1.0])

        avg, cams = score_all_cams(per_cam, builder)
        rows.append({"name": f"lift_only:{name}", "average_mm": avg, "per_cam_mm": cams})
        print(f"lift_only:{name} {avg:.2f}", flush=True)

    # 3) Default MixSTE+MAG+MB81 equal-rest with MP 0.35
    default_names = [
        n
        for n in (
            "mixste_3d_243.onnx",
            "motionagformer_3d_243.onnx",
            "motionbert3d_81.onnx",
        )
        if all(n in c["placed"] for c in per_cam)
    ]
    for w_mp in (0.20, 0.30, 0.35, 0.40, 0.50, 0.60):
        if not default_names:
            break

        def builder(cache, names=default_names, wmp=w_mp):
            lifts = [cache["placed"][n] + cache["mp"][:, 0:1] for n in names]
            rest = (1.0 - wmp) / len(lifts)
            return ensemble_multi(cache["mp"], lifts, weights=[wmp] + [rest] * len(lifts))

        avg, cams = score_all_cams(per_cam, builder)
        rows.append(
            {
                "name": f"ens:{'+'.join(default_names)}|mp={w_mp}",
                "average_mm": avg,
                "per_cam_mm": cams,
                "lifters": default_names,
                "w_mp": w_mp,
            }
        )
        print(f"ens mp={w_mp} {avg:.2f}", flush=True)

    # 4) Triple including MB-243 instead of / in addition to MB-81
    for combo in (
        ["mixste_3d_243.onnx", "motionagformer_3d_243.onnx", "motionbert3d_243.onnx"],
        ["mixste_3d_243.onnx", "motionbert3d_81.onnx", "motionbert3d_243.onnx"],
        [
            "mixste_3d_243.onnx",
            "motionagformer_3d_243.onnx",
            "motionbert3d_81.onnx",
            "motionbert3d_243.onnx",
        ],
        ["motionagformer_3d_243.onnx", "motionbert3d_81.onnx"],
        ["mixste_3d_243.onnx", "motionagformer_3d_243.onnx"],
    ):
        names = [n for n in combo if all(n in c["placed"] for c in per_cam)]
        if len(names) < 1:
            continue
        for w_mp in (0.25, 0.35, 0.45):

            def builder(cache, ns=names, wmp=w_mp):
                lifts = [cache["placed"][n] + cache["mp"][:, 0:1] for n in ns]
                rest = (1.0 - wmp) / len(lifts)
                return ensemble_multi(
                    cache["mp"], lifts, weights=[wmp] + [rest] * len(lifts)
                )

            avg, cams = score_all_cams(per_cam, builder)
            rows.append(
                {
                    "name": f"combo:{'+'.join(names)}|mp={w_mp}",
                    "average_mm": avg,
                    "per_cam_mm": cams,
                }
            )
            print(f"combo {names} mp={w_mp} {avg:.2f}", flush=True)

    # 5) Axis sign flips on best single lifter (relative to current Y-up Z-flip
    # already applied inside lift_coco17_sequence — extra flips here).
    best_single = min(
        (r for r in rows if r["name"].startswith("lift_only:")),
        key=lambda r: r["average_mm"],
        default=None,
    )
    if best_single:
        bname = best_single["name"].split(":", 1)[1]
        for signs in itertools.product([-1.0, 1.0], repeat=3):
            if signs == (1.0, 1.0, 1.0):
                continue

            def builder(cache, n=bname, sg=signs):
                lift = apply_axis(cache["placed"][n], sg) + cache["mp"][:, 0:1]
                return ensemble_multi(cache["mp"], [lift], weights=[0.35, 0.65])

            avg, cams = score_all_cams(per_cam, builder)
            rows.append(
                {
                    "name": f"axis:{bname}|{signs}",
                    "average_mm": avg,
                    "per_cam_mm": cams,
                }
            )
            print(f"axis {signs} {avg:.2f}", flush=True)

    # 6) Per-joint blend: limbs from lifter, torso from MP (heuristic)
    limb_idx = [5, 6, 7, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19]
    if default_names:

        def builder(cache, names=default_names):
            lifts = [cache["placed"][n] + cache["mp"][:, 0:1] for n in names]
            rest = 0.65 / len(lifts)
            blended = ensemble_multi(
                cache["mp"], lifts, weights=[0.35] + [rest] * len(lifts)
            )
            out = cache["mp"].copy()
            # Kabsch-align blended then take limbs
            al = ensemble_multi(cache["mp"], [blended], weights=[0.0, 1.0])
            out[:, limb_idx] = al[:, limb_idx]
            out = out - out[:, 0:1] + cache["mp"][:, 0:1]
            return out

        avg, cams = score_all_cams(per_cam, builder)
        rows.append(
            {
                "name": "perjoint_limbs_from_ens",
                "average_mm": avg,
                "per_cam_mm": cams,
            }
        )
        print(f"perjoint_limbs_from_ens {avg:.2f}", flush=True)

    rows.sort(key=lambda r: r["average_mm"])
    best = rows[0]
    baseline = next(
        (r for r in rows if "mixste" in r["name"] and "mp=0.35" in r["name"]),
        rows[0],
    )
    out = {
        "protocol": "hip-relative MPJPE on BODY after SpatialAdapter + ensemble (no FK)",
        "lifters_present": [p.name for p in lifters],
        "best": best,
        "top10": rows[:10],
        "baseline_ref": baseline,
        "n_configs": len(rows),
        "thresholds_unchanged": {"real_mono_mpjpe_mm": 50.0},
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps({"best": best, "top5": rows[:5]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
