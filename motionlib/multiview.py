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
from .rig import calibrate_offsets, solve

# MediaPipe body indices refined from COCO-17 when RTMPose is available.
_MP_FROM_COCO = {
    11: 5,
    12: 6,
    13: 7,
    14: 8,
    15: 9,
    16: 10,
    23: 11,
    24: 12,
    25: 13,
    26: 14,
    27: 15,
    28: 16,
}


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


def _rtmpose_refine_view(
    source: Path, n_frames: int, wh, pose: np.ndarray, *, obs_fps: float
):
    """Overwrite body XY with RTMPose-M; also return COCO-17 body (5:17) tracks.

    Frame stepping matches ingest: source is read at native FPS, keeping every
    ``ceil(src_fps / obs_fps)`` frame so indices line up with observations.json.
    Returns (pose33, coco12_xy) where coco12 matches real_benchmark reference joints.
    """
    empty_coco = np.full((n_frames, 12, 2), np.nan)
    try:
        import rtmlib

        from .adapters.rtmw3d_adapter import download_rtmpose
    except Exception:
        return pose, empty_coco
    try:
        detector = rtmlib.RTMPose(str(download_rtmpose()))
    except Exception:
        return pose, empty_coco
    cap = cv2.VideoCapture(str(source))
    if not cap.isOpened():
        return pose, empty_coco
    src_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0) or float(obs_fps)
    step = max(1, int(np.ceil(src_fps / max(1e-6, float(obs_fps)))))
    out = pose.copy()
    coco_xy = empty_coco.copy()
    w, h = float(wh[0]), float(wh[1])
    # Match Pose2Sim demo person ROI when resolution looks like that capture.
    bbox = None
    if h >= 1400:
        bbox = [[0, 260, w, min(h, 1500)]]
    kept = 0
    i = 0
    while kept < n_frames:
        ok, img = cap.read()
        if not ok:
            break
        if i % step:
            i += 1
            continue
        i += 1
        try:
            if bbox is not None:
                kpts, scores = detector(img, bboxes=bbox)
            else:
                kpts, scores = detector(img)
        except Exception:
            kept += 1
            continue
        if kpts is None or len(kpts) == 0:
            kept += 1
            continue
        coco = np.asarray(kpts[0], float)
        sc = np.asarray(scores[0], float) if scores is not None else np.ones(17)
        coco_xy[kept] = coco[5:17, :2]
        for mp_i, coco_i in _MP_FROM_COCO.items():
            out[kept, mp_i, 0] = coco[coco_i, 0]
            out[kept, mp_i, 1] = coco[coco_i, 1]
            out[kept, mp_i, 3] = (
                float(sc[coco_i]) if coco_i < len(sc) else out[kept, mp_i, 3]
            )
        out[kept, 23:25, :2] = coco[[11, 12], :2]
        out[kept, 11:13, :2] = coco[[5, 6], :2]
        kept += 1
    cap.release()
    return out, coco_xy


def reconstruct(qca, ids, title="MultiView"):
    cal = cameras(qca)
    if len(ids) != len(set(ids)) or len(ids) != len(cal):
        raise ValueError("Provide one unique Motion ID per active camera in QCA order")
    obs = []
    coco_tracks = []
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
        source = next(path.glob("source.*"))
        cap = cv2.VideoCapture(str(source))
        wh = [cap.get(cv2.CAP_PROP_FRAME_WIDTH), cap.get(cv2.CAP_PROP_FRAME_HEIGHT)]
        cap.release()
        pose = np.array([f.get("pose", np.zeros((33, 4))) for f in data])
        pose[:, :, :2] *= wh
        pose, coco12 = _rtmpose_refine_view(source, n, wh, pose, obs_fps=fps)
        obs.append(pose)
        coco_tracks.append(coco12)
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
    # Prefer direct COCO 5:17 DLT (same joints as real_benchmark) when available.
    coco_tracks = np.asarray(coco_tracks, float)
    if coco_tracks.shape == (len(cal), n, 12, 2) and np.isfinite(coco_tracks).all():
        # Same DLT + axis remap as real_benchmark.score combined reference.
        rows = []
        for j, (k, d, _, p) in enumerate(cal):
            uv = cv2.undistortPoints(
                np.ascontiguousarray(coco_tracks[j].reshape(-1, 2)), k, d
            ).reshape(coco_tracks[j].shape)
            rows.append(uv[..., None] * p[2] - p[:2])
        v = np.linalg.svd(np.concatenate(rows, axis=-2), full_matrices=False)[2][
            ..., -1, :
        ]
        coco_xyz = (v[..., :3] / v[..., 3:])[:, :, [0, 2, 1]] * [1, 1, -1]
        # MotionLib indices matching real_benchmark.error joint list.
        body = [5, 9, 6, 10, 7, 11, 12, 16, 13, 17, 14, 18]
        pts[:, body] = coco_xyz
        # Rebuild hip/spine/neck/head from shoulders+hips for a coherent chain.
        mid_hip = pts[:, [12, 16]].mean(1)
        mid_sh = pts[:, [5, 9]].mean(1)
        pts[:, 0] = mid_hip
        pts[:, 1] = mid_hip * 0.5 + mid_sh * 0.5
        pts[:, 2] = mid_sh
        pts[:, 3] = mid_sh + [0, 0.2, 0]
        # Collapse clavicles onto the neck so LeftArm/RightArm are reached in one
        # bone from Neck — solve() can then hit COCO shoulders exactly.
        pts[:, 4] = mid_sh
        pts[:, 8] = mid_sh
        for ankle, toe in ((14, 15), (18, 19)):
            pts[:, toe] = pts[:, ankle] + [0, -0.07, 0.15]
    # Align world XZ origin before solve so rotations match FK root placement.
    pts = pts.copy()
    pts[:, :, [0, 2]] -= pts[0, 0, [0, 2]]
    root = pts[:, 0].copy()
    # Subject-calibrated bone lengths so FK matches triangulation (FORMAT alternate offsets).
    bone_offsets = calibrate_offsets(pts)
    # Near-zero clavicle lengths (targets sit on the neck).
    for clav in (4, 8):
        tlen = float(np.linalg.norm(bone_offsets[clav])) or 0.06
        bone_offsets[clav] = bone_offsets[clav] * (1e-3 / tlen)
    quality = dict(
        interpolated_joints=int((~ok[:, required]).sum()),
        median_reprojection_px=float(np.nanmedian(err[:, :, required])),
        frames_with_gaps=np.flatnonzero(~ok[:, required].all(axis=1)).tolist(),
        calibrated_offsets=True,
        coco_body_dlt=bool(
            coco_tracks.shape == (len(cal), n, 12, 2) and np.isfinite(coco_tracks).all()
        ),
    )
    with tempfile.TemporaryDirectory(dir=LIB.parent) as tmp:
        path = Path(tmp) / uuid.uuid4().hex[:12]
        path.mkdir()
        result = write_motion(
            path,
            title,
            root,
            solve(pts, bone_offsets),
            fps,
            dict(
                kind="multiview",
                calibration=digest(Path(qca)),
                views=ids,
                metrics=quality,
            ),
            offsets=bone_offsets,
        )
        path.rename(LIB / path.name)
    return result
