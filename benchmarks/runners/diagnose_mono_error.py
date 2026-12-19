"""Diagnose mono MPJPE error sources vs DLT GT (hip-relative)."""

from __future__ import annotations

import contextlib
import json
import sys
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from motionlib.capture import joints, model  # noqa: E402
from motionlib.depth import adaptive_lift, fuse  # noqa: E402
from motionlib.multiview import cameras  # noqa: E402
from motionlib.rig import calibrate_offsets, fk, solve  # noqa: E402
from real_benchmark import dlt, reference  # noqa: E402

BODY = [5, 9, 6, 10, 7, 11, 12, 16, 13, 17, 14, 18]
FOLDER = Path.home() / ".motionlib" / "benchmark"


def center(a):
    return a - a[..., 6:8, :].mean(-2, keepdims=True)


def mpjpe(pred, gt):
    e = np.linalg.norm(center(pred) - center(gt), axis=-1) * 1000
    return float(e.mean()), float(np.median(e)), float(np.percentile(e, 95))


def procrustes_align(X, Y):
    Xc = X - X.mean(0)
    Yc = Y - Y.mean(0)
    M = Xc.T @ Yc
    U, _S, Vt = np.linalg.svd(M)
    R = U @ Vt
    if np.linalg.det(R) < 0:
        U = U.copy()
        U[:, -1] *= -1
        R = U @ Vt
    return Xc @ R


def run_cam(ci, files):
    v = mp.tasks.vision
    opts = v.PoseLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(model("heavy"))),
        running_mode=v.RunningMode.VIDEO,
    )
    cap = cv2.VideoCapture(str(files[ci]))
    worlds, xys, wh = [], [], None
    with v.PoseLandmarker.create_from_options(opts) as body:
        for n in range(100):
            ok, img = cap.read()
            if not ok:
                break
            if n % 2:
                continue
            if max(img.shape) > 960:
                s = 960 / max(img.shape)
                img = cv2.resize(img, None, fx=s, fy=s)
            h, w = img.shape[:2]
            wh = (w, h)
            mi = mp.Image(
                image_format=mp.ImageFormat.SRGB,
                data=cv2.cvtColor(img, cv2.COLOR_BGR2RGB),
            )
            stamp = int(n * 1000 / max(cap.get(cv2.CAP_PROP_FPS), 1))
            res = body.detect_for_video(mi, stamp)
            if not res.pose_landmarks:
                worlds.append(None)
                xys.append(None)
                continue
            lm = res.pose_landmarks[0]
            world = joints(
                np.array([[p.x, -p.y, -p.z] for p in res.pose_world_landmarks[0]])
            )
            xy_px = joints(np.array([[p.x * w, p.y * h] for p in lm]))
            worlds.append(world)
            xys.append(xy_px)
    cap.release()
    return worlds, xys, wh


def main():
    files = [FOLDER / f"cam0{i}.mp4" for i in range(1, 5)]
    qca = FOLDER / "qca"
    weights = FOLDER / "rt.zip"
    cal = cameras(qca)
    with contextlib.redirect_stdout(sys.stderr):
        xy = reference(files, weights)
    gts = []
    for i in range(4):
        others = [j for j in range(4) if j != i]
        gts.append(dlt(cal, xy, others) @ cal[i][2].T)
    gts = np.asarray(gts)

    worlds, xys, wh = run_cam(0, files)
    F = len(worlds)
    print("frames", F, "wh", wh)
    gt = gts[0][:F]
    variants = {}

    raw_full = np.asarray(
        [np.zeros((12, 3)) if w is None else w[BODY] for w in worlds]
    )
    variants["raw_mp_world"] = mpjpe(raw_full, gt)

    fused = []
    for w, x in zip(worlds, xys):
        if w is None:
            fused.append(np.zeros((12, 3)))
            continue
        f, _ = fuse(w, x)
        fused.append(f[BODY])
    variants["fuse"] = mpjpe(np.asarray(fused), gt)

    lifted = []
    for w, x in zip(worlds, xys):
        if w is None:
            lifted.append(np.zeros((12, 3)))
            continue
        a, _ = adaptive_lift(w, x, wh[0], wh[1])
        lifted.append(a[BODY])
    variants["adaptive_lift"] = mpjpe(np.asarray(lifted), gt)

    pts = []
    for w, x in zip(worlds, xys):
        if w is None:
            pts.append(np.zeros((20, 3)))
            continue
        a, _ = adaptive_lift(w, x, wh[0], wh[1])
        pts.append(a)
    pts = np.asarray(pts)
    q = solve(pts)
    fk_pts = fk(pts[:, 0], q)[:, BODY]
    variants["solve_fk_generic"] = mpjpe(fk_pts, gt)
    off = calibrate_offsets(pts)
    q2 = solve(pts, off)
    fk2 = fk(pts[:, 0], q2, off)[:, BODY]
    variants["solve_fk_calibrated"] = mpjpe(fk2, gt)

    # Prefer raw MP world through solve+FK (skip fuse)
    pts_raw = np.asarray(
        [np.zeros((20, 3)) if w is None else w.copy() for w in worlds]
    )
    # place hips at raw positions
    off_r = calibrate_offsets(pts_raw)
    qr = solve(pts_raw, off_r)
    fkr = fk(pts_raw[:, 0], qr, off_r)[:, BODY]
    variants["raw_mp_solve_fk_cal"] = mpjpe(fkr, gt)

    gtc = center(gt)
    proc = []
    for i in range(F):
        if worlds[i] is None:
            proc.append(np.zeros((12, 3)))
            continue
        proc.append(procrustes_align(center(raw_full[i : i + 1])[0], gtc[i]))
    variants["raw_mp_procrustes"] = mpjpe(np.asarray(proc), gtc)

    scale_only = []
    for i in range(F):
        X = center(raw_full[i : i + 1])[0]
        Y = gtc[i]
        sx = np.linalg.norm(X)
        sy = np.linalg.norm(Y)
        scale_only.append(X * (sy / max(sx, 1e-8)))
    variants["raw_mp_uniform_scale"] = mpjpe(np.asarray(scale_only), gtc)

    # Global rigid (R,s) fit across all frames
    X_all = center(raw_full).reshape(-1, 3)
    Y_all = gtc.reshape(-1, 3)
    # Kabsch with scale
    Xc = X_all - X_all.mean(0)
    Yc = Y_all - Y_all.mean(0)
    M = Xc.T @ Yc
    U, S, Vt = np.linalg.svd(M)
    R = U @ Vt
    if np.linalg.det(R) < 0:
        U = U.copy()
        U[:, -1] *= -1
        R = U @ Vt
    scale = S.sum() / max((Xc**2).sum(), 1e-12)
    aligned = (center(raw_full) @ R) * scale
    variants["raw_mp_global_similarity"] = mpjpe(aligned, gtc)

    print(
        json.dumps(
            {k: {"mean": v[0], "median": v[1], "p95": v[2]} for k, v in variants.items()},
            indent=2,
        )
    )
    print("\nLimb lengths GT vs MP (cam0 mean mm):")
    pairs = [
        (0, 2, "upperarmL"),
        (2, 4, "forearmL"),
        (1, 3, "upperarmR"),
        (3, 5, "forearmR"),
        (6, 8, "thighL"),
        (8, 10, "shinL"),
        (7, 9, "thighR"),
        (9, 11, "shinR"),
        (0, 1, "shoulder"),
        (6, 7, "hips"),
    ]
    for a, b, name in pairs:
        gt_len = np.linalg.norm(gt[:, a] - gt[:, b], axis=1).mean() * 1000
        mp_len = np.linalg.norm(raw_full[:, a] - raw_full[:, b], axis=1).mean() * 1000
        print(
            f"  {name:12s} GT={gt_len:6.1f} MP={mp_len:6.1f} "
            f"ratio={mp_len / max(gt_len, 1e-6):.3f}"
        )


if __name__ == "__main__":
    main()
