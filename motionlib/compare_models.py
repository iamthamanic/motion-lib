"""Compare MediaPipe Heavy vs RTMW3D vs spatial reconstruction on identical video."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from .adapters import available_backends, get_backend
from .rig import fk, solve
from .stabilize import count_jumps


def _run_backend(name: str, video: Path, max_frames: int = 90) -> dict[str, Any]:
    backend = get_backend(name)
    if not backend.available():
        return dict(name=name, available=False, error="backend unavailable")
    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 24
    step = max(1, int(np.ceil(fps / 30)))
    pts = []
    try:
        backend.open({})
        i = 0
        while len(pts) < max_frames:
            ok, img = cap.read()
            if not ok:
                break
            if i % step:
                i += 1
                continue
            if max(img.shape) > 960:
                s = 960 / max(img.shape)
                img = cv2.resize(img, None, fx=s, fy=s)
            stamp = round(i * 1000 / fps)
            try:
                r = backend.estimate(img, stamp, {})
            except Exception as e:
                return dict(name=name, available=True, error=str(e), frames=len(pts))
            if r is not None:
                pts.append(r.points)
            i += 1
    finally:
        backend.close()
        cap.release()
    if len(pts) < 2:
        return dict(name=name, available=True, error="no detections", frames=0)
    arr = np.stack(pts)
    # Hip-relative for fair MPJPE-style self metrics
    rel = arr - arr[:, :1]
    root = arr[:, 0].copy()
    root -= root[0]
    q = solve(arr)
    recon = fk(root, q)
    return dict(
        name=name,
        available=True,
        frames=len(arr),
        fps=fps / step,
        mean_bone_error_mm=float(
            np.linalg.norm((recon - recon[:, :1]) - rel, axis=2).mean() * 1000
        ),
        jump_count=count_jumps(arr, fps / step),
        root_z_range_m=float(np.ptp(arr[:, 0, 2])),
        root_xy_range_m=[float(np.ptp(arr[:, 0, 0])), float(np.ptp(arr[:, 0, 1]))],
        sample_hip=arr[len(arr) // 2, 0].round(4).tolist(),
    )


def pairwise_mpjpe(a: np.ndarray, b: np.ndarray) -> float:
    n = min(len(a), len(b))
    x = a[:n] - a[:n, :1]
    y = b[:n] - b[:n, :1]
    return float(np.linalg.norm(x - y, axis=2).mean() * 1000)


def compare_video(
    video: Path,
    backends: tuple[str, ...] = ("mediapipe", "spatial", "rtmw3d"),
    out: Path | None = None,
) -> dict[str, Any]:
    """Run each available backend on the same file and report metrics."""
    results = []
    clouds = {}
    for name in backends:
        row = _run_backend(name, video)
        results.append(row)
        if row.get("available") and "error" not in row:
            # Re-run lightly to get points for pairwise — reuse by storing in meta
            pass

    # Pairwise on overlapping successful backends via second pass collecting points
    points = {}
    for name in backends:
        b = get_backend(name)
        if not b.available():
            continue
        cap = cv2.VideoCapture(str(video))
        fps = cap.get(cv2.CAP_PROP_FPS) or 24
        step = max(1, int(np.ceil(fps / 30)))
        pts = []
        try:
            b.open({})
            i = 0
            while len(pts) < 60:
                ok, img = cap.read()
                if not ok:
                    break
                if i % step:
                    i += 1
                    continue
                if max(img.shape) > 960:
                    s = 960 / max(img.shape)
                    img = cv2.resize(img, None, fx=s, fy=s)
                try:
                    r = b.estimate(img, round(i * 1000 / fps), {})
                except Exception:
                    break
                if r is not None:
                    pts.append(r.points)
                i += 1
        except Exception:
            pts = []
        finally:
            b.close()
            cap.release()
        if len(pts) >= 2:
            points[name] = np.stack(pts)

    pairs = {}
    names = list(points)
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            pairs[f"{names[i]}_vs_{names[j]}_mpjpe_mm"] = pairwise_mpjpe(
                points[names[i]], points[names[j]]
            )

    report = dict(
        video=str(video),
        backends=available_backends(),
        per_backend=results,
        pairwise_mpjpe_mm=pairs,
        note=(
            "Self metrics are reconstruction consistency; pairwise is hip-relative "
            "MPJPE between backends on the same frames — not absolute ground truth."
        ),
    )
    if out:
        out.write_text(json.dumps(report, indent=2), encoding="utf8")
    return report
