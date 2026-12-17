"""Synchronized, calibrated multicamera reconstruction in metres."""

import tempfile
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

import cv2
import numpy as np
from scipy.ndimage import gaussian_filter1d

from .capture import joints
from .core import LIB, digest, get, read, validate, write_motion
from .rig import solve


def cameras(file):
    """Qualisys QCA with unbinned pixel coordinates, serial order as in XML."""
    if Path(file).stat().st_size > 2_000_000:
        raise ValueError("QCA too large")
    result = []
    for c in ET.parse(file).findall("cameras/camera"):
        if c.get("active") == "0":
            continue
        t = c.find("transform")
        s = c.find("intrinsic")
        orient = np.array(
            [[float(t.get(f"r{i}{j}")) for j in range(1, 4)] for i in range(1, 4)]
        )
        center = np.array([float(t.get(x)) for x in "xyz"]) / 1000
        K = np.eye(3)
        K[0, 0], K[1, 1], K[0, 2], K[1, 2] = [
            float(s.get(name)) / 64
            for name in ["focalLengthU", "focalLengthV", "centerPointU", "centerPointV"]
        ]
        d = np.array(
            [
                float(s.get(name, "0"))
                for name in [
                    "radialDistortion1",
                    "radialDistortion2",
                    "tangentalDistortion1",
                    "tangentalDistortion2",
                ]
            ]
        )
        rot = np.diag([1, -1, -1]) @ orient
        if not np.allclose(rot @ rot.T, np.eye(3), atol=0.002):
            raise ValueError("Invalid rotation")
        result.append((K, d, orient, np.column_stack([rot, -rot @ center])))
    return result


def triangulate(cal, xy, weights):
    if len(cal) < 2 or len(cal) != len(xy):
        raise ValueError("At least two matching cameras required")
    rows = []
    obs = []
    for j, (k, d, _, p) in enumerate(cal):
        uv = cv2.undistortPoints(
            np.ascontiguousarray(xy[j].reshape(-1, 2), dtype=float), k, d
        ).reshape(xy[j].shape)
        rows.append(uv[..., None] * p[2] - p[:2])
        obs.append(uv)
    residual = np.ones_like(weights)
    for _ in range(4):
        rows_w = [
            row * np.sqrt(weights[i] / residual[i])[..., None, None]
            for i, row in enumerate(rows)
        ]
        mat = np.concatenate(rows_w, axis=-2)
        v = np.linalg.svd(mat, full_matrices=False)[2][..., -1, :]
        with np.errstate(divide="ignore", invalid="ignore"):
            xyz = v[..., :3] / v[..., 3:]
        errors = []
        for i, (k, _, _, p) in enumerate(cal):
            a = xyz @ p[:, :3].T + p[:, 3]
            uv = a[:, :, :2] / np.maximum(a[:, :, 2:], 1e-6)
            errors.append(np.linalg.norm((uv - obs[i]) * [k[0, 0], k[1, 1]], axis=-1))
        residual = 1 + (np.asarray(errors) / 18) ** 2
    reliable = ((np.array(errors) < 55) & (weights > 0.1)).sum(axis=0) >= 2
    reliable &= np.isfinite(xyz).all(axis=2)
    return xyz, reliable, np.array(errors)


def reconstruct(qca, ids, title="MultiView"):
    cal = cameras(qca)
    if len(ids) != len(set(ids)) or len(ids) != len(cal):
        raise ValueError("Provide one unique Motion ID per active camera in QCA order")
    obs = []
    fps = None
    n = None
    for key in ids:
        path = get(key)
        validate(path)
        m = read(path / "manifest.json")
        data = read(path / "observations.json")
        if fps is not None and (abs(fps - m["fps"]) > 0.001 or len(data) != n):
            raise ValueError("Unsynchronized frame rates or lengths")
        fps = m["fps"]
        n = len(data)
        cap = cv2.VideoCapture(str(next(path.glob("source.*"))))
        wh = [cap.get(cv2.CAP_PROP_FRAME_WIDTH), cap.get(cv2.CAP_PROP_FRAME_HEIGHT)]
        cap.release()
        pose = np.array([f.get("pose", np.zeros((33, 4))) for f in data])
        pose[:, :, :2] *= wh
        obs.append(pose)
    obs = np.array(obs)
    xyz, ok, err = triangulate(cal, obs[..., :2], obs[..., 3] ** 2)
    required = [7, 8, 11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28, 31, 32]
    for j in required:
        good = np.flatnonzero(ok[:, j])
        if len(good) < max(2, n * 0.35):
            raise ValueError(f"Insufficient agreement for landmark {j}")
        for k in range(3):
            xyz[:, j, k] = np.interp(np.arange(n), good, xyz[good, j, k])
    # Z-up world to right-handed Y-up. Keep actual world displacements.
    pts = np.stack([joints(frame) for frame in xyz])[:, :, [0, 2, 1]] * [1, 1, -1]
    pts = gaussian_filter1d(pts, 0.75, axis=0)
    root = pts[:, 0].copy()
    root[:, [0, 2]] -= root[0, [0, 2]]
    quality = dict(
        interpolated_joints=int((~ok[:, required]).sum()),
        median_reprojection_px=float(np.nanmedian(err[:, :, required])),
        frames_with_gaps=np.flatnonzero(~ok[:, required].all(axis=1)).tolist(),
    )
    with tempfile.TemporaryDirectory(dir=LIB.parent) as tmp:
        path = Path(tmp) / uuid.uuid4().hex[:12]
        path.mkdir()
        result = write_motion(
            path,
            title,
            root,
            solve(pts),
            fps,
            dict(
                kind="multiview",
                calibration=digest(Path(qca)),
                views=ids,
                metrics=quality,
            ),
        )
        path.rename(LIB / path.name)
    return result
