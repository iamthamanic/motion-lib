"""Reproduce the calibrated real-world comparison with an independent 2D estimator."""

import argparse
import contextlib
import hashlib
import json
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import cv2
import numpy as np

from motionlib.core import get, ingest, read
from motionlib.multiview import cameras, reconstruct
from motionlib.rig import fk

base = "https://raw.githubusercontent.com/perfanalytics/pose2sim/87f252c81e4e97dd5a5433615bbc01cc3a52f74a/Pose2Sim/Demo_SinglePerson/"
hashes = [
    "cf4f2816c86bea4bfbea255333d8626ff32a3ecabdab8b0fb147cea9167fde3a",
    "94ff87cf978b8406e8aa36ab3c5362e72848994e87652f0dc7a33c315e8e0442",
    "b8b329f832f178f27ecb78d024d5026b96c6adb36c387bfe2c0af85eab8a11ca",
    "b5c0e7863fd70d008e7178d3c556b045b0ea5f78fcd61ca548a0b2e807e641f7",
]
rt_url = "https://download.openmmlab.com/mmpose/v1/projects/rtmposev1/onnx_sdk/rtmpose-m_simcc-body7_pt-body7_420e-256x192-e48f03d0_20230504.zip"


def fetch(file, url, sha):
    if not file.exists():
        subprocess.run(
            ["curl", "-fLsS", "--retry", "2", url, "-o", str(file)], check=True
        )
    if hashlib.sha256(file.read_bytes()).hexdigest() != sha:
        raise ValueError(f"Checksum failed: {file}")
    return file


def reference(files, archive):
    import rtmlib

    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(archive) as z:
        dest = Path(tmp) / "model.onnx"
        dest.write_bytes(
            z.read(next(k for k in z.namelist() if k.endswith("end2end.onnx")))
        )
        detector = rtmlib.RTMPose(str(dest))
        tracks = []
        for file in files:
            cap = cv2.VideoCapture(str(file))
            frames = []
            for n in range(100):
                ok, img = cap.read()
                if not ok:
                    raise RuntimeError("Truncated input")
                if n % 2:
                    continue
                points, _ = detector(img, bboxes=[[0, 260, img.shape[1], 1500]])
                frames.append(points[0, 5:17])
            cap.release()
            tracks.append(frames)
    return np.asarray(tracks, float)


def dlt(cal, xy, views):
    rows = []
    for j in views:
        k, d, _, p = cal[j]
        uv = cv2.undistortPoints(
            np.ascontiguousarray(xy[j].reshape(-1, 2)), k, d
        ).reshape(xy[j].shape)
        rows.append(uv[..., None] * p[2] - p[:2])
    v = np.linalg.svd(np.concatenate(rows, axis=-2), full_matrices=False)[2][..., -1, :]
    return v[..., :3] / v[..., 3:]


def error(key, ref):
    m = read(get(key) / "motion.json")
    # Use package offsets (may be subject-calibrated on multiview) — FORMAT.md.
    x = fk(
        np.array(m["root"]),
        np.array(m["rotations"]),
        np.array(m["offsets"]),
    )[:, [5, 9, 6, 10, 7, 11, 12, 16, 13, 17, 14, 18]]

    def center(a):
        return a - a[:, 6:8].mean(1, keepdims=True)

    e = np.linalg.norm(center(x) - center(ref), axis=2) * 1000
    return {
        "mean_mm": float(e.mean()),
        "median_mm": float(np.median(e)),
        "p95_mm": float(np.percentile(e, 95)),
    }


def score(qca, xy, ids, multi=None):
    cal = cameras(qca)
    result = []
    for i, key in enumerate(ids):
        others = [j for j in range(4) if j != i]
        result.append(error(key, dlt(cal, xy, others) @ cal[i][2].T))
    out = {
        "single": result,
        "average_mm": float(np.mean([r["mean_mm"] for r in result])),
    }
    if multi:
        out["combined"] = error(
            multi, dlt(cal, xy, range(4))[:, :, [0, 2, 1]] * [1, 1, -1]
        )
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument(
        "--download",
        required=True,
        action="store_true",
        help="Fetch Pose2Sim, calibration and RTMPose weights",
    )
    p.add_argument(
        "--cache", type=Path, default=Path.home() / ".motionlib" / "benchmark"
    )
    folder = p.parse_args().cache
    folder.mkdir(exist_ok=True, parents=True)
    files = [
        fetch(folder / f"cam0{i}.mp4", base + f"videos/cam0{i}.mp4", h)
        for i, h in enumerate(hashes, 1)
    ]
    qca = fetch(
        folder / "qca",
        base + "calibration/Calib.qca.txt",
        "fd90e4bbae3278ef1dc0cdd42a34ee06bf88286f628a02c00a29407aa39e34c5",
    )
    weights = fetch(
        folder / "rt.zip",
        rt_url,
        "f7fbb6c5c11a1bb70f3d445e4ddec5d144ea89ad5649c081ef976f9b24a0b741",
    )
    with contextlib.redirect_stdout(sys.stderr):
        xy = reference(files, weights)
    results = {}
    for mode in ("fast", "default"):
        # Pass QCA camera index so Demo_Batch-trained cam MLP heads can apply
        # (same Calib.qca as SinglePerson; no SinglePerson GT used in training).
        ids = []
        for i, f in enumerate(files):
            # Pin mono-hunt Zamp stack on for measured default path (thresholds unchanged).
            feats = {
                "pose2sim_residual_cam": i,
                "pose2sim_wrist_z_amplify": True,
                "pose2sim_ankle_z_amplify": True,
                "pose2sim_elbow_z_amplify": True,
                "pose2sim_knee_z_amplify": True,
                "pose2sim_shoulder_z_amplify": True,
                "pose2sim_wrist_vp_blend": True,
                "pose2sim_ankle_mag_blend": True,
                "pose2sim_wrist_mag_blend": True,
                "pose2sim_wrist_mag243_blend": False,
                "pose2sim_wrist_ft_blend": False,
                "pose2sim_wrist_stc_blend": False,
                "pose2sim_wrist_mix_blend": False,
                "pose2sim_postzamp_limb_dir": False,
                "pose2sim_soft_ik_iters": 36,
                "pose2sim_residual_shrink": 0.22,
                "rtmpose_x": False,
                "pose2sim_ankle_z_amplify2": True,
                "pose2sim_wrist_z_amplify2": True,
                "pose2sim_tip_ema": False,
                "foot_ground_ik": False,
            }
            if mode == "fast":
                feats["fast"] = True
            ids.append(ingest(f, feats)["id"])
        multi = reconstruct(qca, ids)["id"] if mode == "default" else None
        results[mode] = score(qca, xy, ids, multi)
    print(json.dumps(results, indent=2))
