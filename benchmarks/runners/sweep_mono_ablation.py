#!/usr/bin/env python3
"""Fast mono ablations with on-disk lift cache (Pose2Sim LOO, hip-relative).

Caches SpatialAdapter + ONNX lifts once, then scores many free configs
(weights, MAG, TT refine, hypothesis select, MB-243). Thresholds unchanged.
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
from motionlib.motionbert_lift import (  # noqa: E402
    available_lifters,
    ensemble_multi,
    lift_coco17_sequence,
    refine_depth_sign_to_2d,
    refine_scale_to_2d,
    select_hypothesis,
)
from motionlib.multiview import cameras  # noqa: E402
from real_benchmark import dlt, reference  # noqa: E402

BODY = [5, 9, 6, 10, 7, 11, 12, 16, 13, 17, 14, 18]
FOLDER = Path.home() / ".motionlib" / "benchmark"
CACHE = ROOT / "benchmarks" / "results" / "mono-lift-cache.npz"
OUT = ROOT / "benchmarks" / "results" / "mono-ablation-sweep.json"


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


def build_cache() -> dict:
    files = [FOLDER / f"cam0{i}.mp4" for i in range(1, 5)]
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

    payload = {"lifter_names": [p.name for p in lifters]}
    for ci, path in enumerate(files):
        print(f"extract+lift cam{ci+1}", file=sys.stderr)
        worlds, cocos, planar, wh = extract_cam(path)
        if any(w is None or c is None for w, c in zip(worlds, cocos)):
            raise RuntimeError(f"cam{ci+1} missing frames")
        mp_arr = np.asarray(worlds, float)
        coco_arr = np.asarray(cocos, float)
        placed = {}
        for path_onnx in lifters:
            print(f"  {path_onnx.name}", file=sys.stderr)
            mb = lift_coco17_sequence(
                coco_arr, float(wh[0]), float(wh[1]), onnx_path=path_onnx
            )
            if mb is None:
                continue
            placed[path_onnx.name] = mb - mb[:, 0:1]
        payload[f"mp{ci}"] = mp_arr
        payload[f"coco{ci}"] = coco_arr
        payload[f"gt{ci}"] = gts[ci][: len(mp_arr)]
        payload[f"planar{ci}"] = float(np.mean(planar))
        payload[f"wh{ci}"] = np.asarray(wh, float)
        for name, arr in placed.items():
            payload[f"lift{ci}_{name}"] = arr
    np.savez_compressed(CACHE, **payload)
    print(f"wrote {CACHE}", file=sys.stderr)
    return payload


def load_cache() -> dict:
    if not CACHE.exists():
        return build_cache()
    print(f"load {CACHE}", file=sys.stderr)
    z = np.load(CACHE, allow_pickle=True)
    return {k: z[k] for k in z.files}


def cam_bundle(cache: dict, ci: int) -> dict:
    names = [str(x) for x in cache["lifter_names"]]
    placed = {}
    for n in names:
        key = f"lift{ci}_{n}"
        if key in cache:
            placed[n] = cache[key]
    return {
        "mp": cache[f"mp{ci}"],
        "coco": cache[f"coco{ci}"],
        "gt": cache[f"gt{ci}"],
        "wh": tuple(float(x) for x in cache[f"wh{ci}"]),
        "placed": placed,
        "mean_planar": float(cache[f"planar{ci}"]),
    }


def score(name: str, builder) -> dict:
    means = []
    for ci in range(4):
        c = cam_bundle(_CACHE, ci)
        pred = builder(c)
        means.append(mpjpe_mm(pred[:, BODY], c["gt"]))
    avg = float(np.mean(means))
    print(f"{name}: {avg:.2f} { [round(x,1) for x in means] }", flush=True)
    return {"name": name, "average_mm": avg, "per_cam_mm": means}


_CACHE: dict = {}


def main() -> int:
    global _CACHE
    _CACHE = load_cache()
    rows = []

    def ens(c, names, w_mp, tt=False, hyp=False):
        lifts = []
        for n in names:
            if n not in c["placed"]:
                return c["mp"]
            lifts.append(c["placed"][n] + c["mp"][:, 0:1])
        if hyp:
            hyps = [c["mp"]] + lifts
            blended = select_hypothesis(hyps, c["coco"], c["wh"][0], c["wh"][1])
            blended = blended - blended[:, 0:1] + c["mp"][:, 0:1]
        elif not lifts:
            blended = c["mp"]
        else:
            rest = (1.0 - w_mp) / len(lifts)
            blended = ensemble_multi(c["mp"], lifts, weights=[w_mp] + [rest] * len(lifts))
        if tt:
            blended = refine_depth_sign_to_2d(
                blended, c["coco"], c["wh"][0], c["wh"][1]
            )
            blended = refine_scale_to_2d(blended, c["coco"], c["wh"][0], c["wh"][1])
        return blended

    base = ["mixste_3d_243.onnx", "motionbert3d_81.onnx"]
    mag = ["mixste_3d_243.onnx", "motionagformer_3d_243.onnx", "motionbert3d_81.onnx"]
    slow = ["mixste_3d_243.onnx", "motionbert3d_243.onnx"]
    quad = [
        "mixste_3d_243.onnx",
        "motionagformer_3d_243.onnx",
        "motionbert3d_81.onnx",
        "motionbert3d_243.onnx",
    ]

    rows.append(score("mp_only", lambda c: c["mp"]))
    rows.append(
        score("baseline_mp0.35_mixste_mb81", lambda c: ens(c, base, 0.35))
    )
    rows.append(score("baseline+tt", lambda c: ens(c, base, 0.35, tt=True)))
    rows.append(score("baseline+hyp", lambda c: ens(c, base, 0.35, hyp=True)))
    rows.append(score("mag_ens_mp0.35", lambda c: ens(c, mag, 0.35)))
    rows.append(score("mag_ens+tt", lambda c: ens(c, mag, 0.35, tt=True)))
    rows.append(score("mb243_ens_mp0.35", lambda c: ens(c, slow, 0.35)))
    rows.append(score("quad_mp0.35", lambda c: ens(c, quad, 0.35)))
    rows.append(score("quad+tt", lambda c: ens(c, quad, 0.35, tt=True)))
    rows.append(score("mixste_only_w0", lambda c: ens(c, ["mixste_3d_243.onnx"], 0.0)))
    rows.append(score("mag_only_w0", lambda c: ens(c, ["motionagformer_3d_243.onnx"], 0.0)))
    rows.append(score("mb81_only_w0", lambda c: ens(c, ["motionbert3d_81.onnx"], 0.0)))
    rows.append(score("mb243_only_w0", lambda c: ens(c, ["motionbert3d_243.onnx"], 0.0)))

    for w in (0.15, 0.25, 0.35, 0.45, 0.55, 0.70, 0.85):
        rows.append(score(f"base_mp{w}", lambda c, ww=w: ens(c, base, ww)))

    # Unequal MixSTE vs MB weights
    for w_mp, w_mix, w_mb in (
        (0.30, 0.45, 0.25),
        (0.30, 0.25, 0.45),
        (0.20, 0.50, 0.30),
        (0.20, 0.30, 0.50),
        (0.10, 0.50, 0.40),
        (0.05, 0.55, 0.40),
        (0.00, 0.60, 0.40),
        (0.00, 0.40, 0.60),
        (0.00, 1.00, 0.00),
        (0.00, 0.00, 1.00),
    ):

        def builder(c, a=w_mp, b=w_mix, d=w_mb):
            lifts = [
                c["placed"]["mixste_3d_243.onnx"] + c["mp"][:, 0:1],
                c["placed"]["motionbert3d_81.onnx"] + c["mp"][:, 0:1],
            ]
            return ensemble_multi(c["mp"], lifts, weights=[a, b, d])

        rows.append(score(f"w={w_mp}/{w_mix}/{w_mb}", builder))

    # Z-only temporal smooth on baseline
    def z_smooth(c, sigma=1.5):
        from scipy.ndimage import gaussian_filter1d

        b = ens(c, base, 0.35)
        out = b.copy()
        out[:, :, 2] = gaussian_filter1d(out[:, :, 2], sigma, axis=0)
        return out

    rows.append(score("baseline+z_smooth1.5", z_smooth))

    rows.sort(key=lambda r: r["average_mm"])
    out = {
        "protocol": "hip-relative BODY MPJPE, SpatialAdapter+ensemble proxy (no FK)",
        "cache": str(CACHE),
        "best": rows[0],
        "top15": rows[:15],
        "baseline": next(
            r for r in rows if r["name"] == "baseline_mp0.35_mixste_mb81"
        ),
        "n": len(rows),
        "thresholds_unchanged": {"real_mono_mpjpe_mm": 50.0},
    }
    OUT.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps({"best": rows[0], "top5": rows[:5]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
