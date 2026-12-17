"""Extract individual body tracks from one short shot. No biometric matching."""

import tempfile
import uuid
from pathlib import Path

import cv2
import numpy as np
from scipy.ndimage import gaussian_filter1d, median_filter
from scipy.optimize import linear_sum_assignment

from .capture import joints, model
from .core import LIB, VIDEO, digest, write_motion
from .depth import apply_root_motion, fuse
from .rig import solve
from .tracking import ByteTracker, associate_poses


def choose_tracks(active, centers, frame):
    """Legacy Hungarian association (kept for unit tests / Fast path)."""
    ids = [k for k, t in enumerate(active) if frame - t[-1][0] <= 6]
    if not ids or not centers:
        return {}
    predictions = []
    for k in ids:
        t = active[k]
        last = t[-1]
        velocity = (
            (last[1] - t[-2][1]) / (last[0] - t[-2][0]) if len(t) > 1 else np.zeros(2)
        )
        predictions.append(last[1] + velocity * min(3, frame - last[0]))
    costs = np.linalg.norm(
        np.array(predictions)[:, None] - np.array(centers)[None, :], axis=-1
    )
    ii, jj = linear_sum_assignment(costs)
    return {j: ids[i] for i, j in zip(ii, jj) if costs[i, j] < 0.085}


def people(src, limit=3, title=None, *, bytetrack: bool = True):
    import mediapipe as mp

    if (
        not 2 <= limit <= 6
        or src.suffix.lower() not in VIDEO
        or src.stat().st_size > 256 * 1024**2
    ):
        raise ValueError("Video, 2–6 actors, max. 256 MiB")
    v = mp.tasks.vision
    opts = v.PoseLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=model("heavy")),
        running_mode=v.RunningMode.VIDEO,
        num_poses=limit,
    )
    cap = cv2.VideoCapture(str(src))
    fps = cap.get(5)
    tracks = []
    id_map: dict[int, int] = {}  # track_id → local index
    byte_tracker = ByteTracker() if bytetrack else None
    if not 1 <= fps <= 240:
        raise ValueError("Bad FPS")
    step = int(np.ceil(fps / 30))
    try:
        with v.PoseLandmarker.create_from_options(opts) as detector:
            for i in range(round(60 * fps) + 1):
                ok, im = cap.read()
                if not ok:
                    break
                if i >= round(60 * fps):
                    raise ValueError("Max. 60 s")
                if i % step:
                    continue
                h, w = im.shape[:2]
                stamp = round(i * 1000 / fps)
                if max(w, h) > 1280:
                    im = cv2.resize(im, None, fx=1280 / max(w, h), fy=1280 / max(w, h))
                result = detector.detect_for_video(
                    mp.Image(
                        image_format=mp.ImageFormat.SRGB,
                        data=cv2.cvtColor(im, cv2.COLOR_BGR2RGB),
                    ),
                    stamp,
                )
                centers = []
                rows = []
                scores = []
                for lm, world in zip(
                    result.pose_landmarks, result.pose_world_landmarks
                ):
                    xy = joints(np.array([[p.x * w, p.y * h] for p in lm]))
                    world_j = joints(np.array([[p.x, -p.y, -p.z] for p in world]))
                    fused, _ = fuse(world_j, xy)
                    a, scale = apply_root_motion(fused, xy, w, h, world_hint=world_j)
                    centers.append(xy[0] / [w, h])
                    scores.append(float(np.mean([p.visibility for p in lm])))
                    rows.append(
                        (
                            a,
                            dict(
                                ms=stamp,
                                visibility=scores[-1],
                                pose=[[p.x, p.y, p.z, p.visibility] for p in lm],
                            ),
                        )
                    )
                if byte_tracker is not None:
                    assoc = associate_poses(centers, scores, byte_tracker)
                    ids = {}
                    for det_i, tid in assoc.items():
                        if tid not in id_map:
                            id_map[tid] = len(tracks)
                            tracks.append([])
                        ids[det_i] = id_map[tid]
                    for k, center in enumerate(centers):
                        if k not in ids:
                            ids[k] = len(tracks)
                            tracks.append([])
                        tracks[ids[k]].append((i // step, center, *rows[k]))
                else:
                    ids = choose_tracks(tracks, centers, i // step)
                    for k, center in enumerate(centers):
                        if k not in ids:
                            ids[k] = len(tracks)
                            tracks.append([])
                        tracks[ids[k]].append((i // step, center, *rows[k]))
    finally:
        cap.release()
    result = []
    LIB.mkdir(parents=True, exist_ok=True)
    checksum = digest(src)
    for t in tracks:
        if len(t) < max(4, fps / step * 0.3):
            continue
        timeline = np.arange(t[0][0], t[-1][0] + 1)
        flat = np.stack([r[2] for r in t]).reshape(len(t), -1)
        pts = np.array(
            [np.interp(timeline, [r[0] for r in t], c) for c in flat.T]
        ).T.reshape(len(timeline), -1, 3)
        # Estimate rotations from relative points only. Remove isolated limb
        # inversions without filtering root translation into the joint angles.
        pts = pts - pts[:, :1]
        window = max(3, 2 * int(fps / step * 0.08) + 1)
        pts = median_filter(pts, size=(window, 1, 1), mode="nearest")
        pts = gaussian_filter1d(pts, max(1.0, 0.055 * fps / step), axis=0)
        # Stabilize image-plane motion with one torso scale per track. Per-frame
        # estimates amplify small crop changes away from the image centre.
        scale = np.median(
            [
                1
                / max(
                    20,
                    np.linalg.norm(
                        np.array(r[3]["pose"][11][:2]) * [w, h]
                        - np.array(r[3]["pose"][23][:2]) * [w, h]
                    )
                    / 0.54,
                )
                for r in t
            ]
        )
        centers = np.array([r[1] for r in t])
        root = np.column_stack(
            [np.interp(timeline, [row[0] for row in t], c) for c in centers.T]
        )
        root = gaussian_filter1d(root, 1.3, axis=0)
        # Keep measured root Z from fused 3D (forward/back); normalize start on XZ
        z = np.array([r[2][0, 2] for r in t], float)
        z = np.interp(timeline, [row[0] for row in t], z)
        z = gaussian_filter1d(z, 1.3)
        root_xy = (root - root[0]) * np.array([w * scale, -h * scale])
        root = np.column_stack([root_xy, z - z[0]]) + np.array([0.0, 0.93, 0.0])
        obs = {r[0]: r[3] for r in t}
        frames = [
            obs.get(n, dict(ms=round(float(n) * 1000 * step / fps), visibility=0))
            for n in timeline
        ]
        with tempfile.TemporaryDirectory(dir=LIB.parent) as tmp:
            path = Path(tmp) / uuid.uuid4().hex[:12]
            path.mkdir()
            result.append(
                write_motion(
                    path,
                    f"{title or src.stem} · {len(result) + 1}",
                    root,
                    solve(pts),
                    fps / step,
                    dict(kind="actor", sha256=checksum, start_frame=t[0][0] * step),
                    frames,
                )
            )
            path.rename(LIB / path.name)
    if not result:
        raise ValueError("Keine stabilen Spuren")
    return result
