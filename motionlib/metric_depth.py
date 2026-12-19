"""Metric monocular depth (Depth-Anything V2 ONNX) for free Z refinement.

Uses ~/.motionlib/models/depth_anything_v2_metric_hypersim_vits.onnx when present.
Samples depth at MotionLib joint pixels and blends hip-relative Z into a 3D pose.
Location: motionlib/metric_depth.py.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

_MODEL = "depth_anything_v2_metric_hypersim_vits.onnx"
_IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], np.float32)
_IMAGENET_STD = np.array([0.229, 0.224, 0.225], np.float32)


def _models_dir() -> Path:
    from .capture import HOME

    d = HOME / "models"
    d.mkdir(parents=True, exist_ok=True)
    return d


def metric_depth_path() -> Path | None:
    p = _models_dir() / _MODEL
    return p if p.exists() and p.stat().st_size > 1_000_000 else None


def estimate_depth_map(bgr: np.ndarray, *, onnx_path: Path | None = None) -> np.ndarray | None:
    """Return metric depth map (H,W) metres, or None if unavailable."""
    try:
        import cv2
        import onnxruntime as ort
    except ImportError:
        return None
    path = Path(onnx_path) if onnx_path else metric_depth_path()
    if path is None:
        return None
    try:
        sess = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    except Exception:
        return None
    h, w = bgr.shape[:2]
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    resized = cv2.resize(rgb, (518, 518), interpolation=cv2.INTER_CUBIC)
    inp = (resized - _IMAGENET_MEAN) / _IMAGENET_STD
    inp = inp.transpose(2, 0, 1)[None].astype(np.float32)
    name = sess.get_inputs()[0].name
    depth = sess.run(None, {name: inp})[0]
    depth = np.asarray(depth, float).reshape(518, 518)
    depth = cv2.resize(depth, (w, h), interpolation=cv2.INTER_LINEAR)
    return depth


def sample_joint_depths(depth: np.ndarray, xy: np.ndarray) -> np.ndarray:
    """Sample depth (metres) at integer pixel joints; shape (J,)."""
    h, w = depth.shape[:2]
    out = np.zeros(len(xy), float)
    for j, (u, v) in enumerate(np.asarray(xy, float)):
        ui = int(np.clip(round(u), 0, w - 1))
        vi = int(np.clip(round(v), 0, h - 1))
        out[j] = float(depth[vi, ui])
    return out


def blend_z_from_depth(
    world20: np.ndarray,
    xy20: np.ndarray,
    depth: np.ndarray,
    *,
    alpha: float = 0.45,
) -> np.ndarray:
    """Blend hip-relative Z toward metric depth samples (camera +Z away).

    ``alpha`` is depth weight (0=keep world). Depth is treated as absolute Z;
    we convert to hip-relative by subtracting hip sample. Sign is matched to
    the current world Z polarity via correlation of deltas.
    """
    w = np.asarray(world20, float).copy()
    xy = np.asarray(xy20, float)
    d = sample_joint_depths(depth, xy)
    hip_d = 0.5 * (d[12] + d[16]) if np.isfinite(d[12]) and np.isfinite(d[16]) else d[0]
    rel_d = d - hip_d
    hip = w[0].copy()
    rel = w - hip
    # Match sign: if depth deltas anti-correlate with world Z, flip.
    mask = np.isfinite(rel_d) & (np.abs(rel[:, 2]) > 1e-4)
    if mask.sum() >= 4:
        corr = float(np.corrcoef(rel[mask, 2], rel_d[mask])[0, 1])
        if corr < 0:
            rel_d = -rel_d
    for j in range(len(w)):
        if not np.isfinite(rel_d[j]):
            continue
        rel[j, 2] = (1.0 - alpha) * rel[j, 2] + alpha * float(rel_d[j])
    return rel - rel[0] + hip


def foot_plane_constrain(world20: np.ndarray, *, ankle_idxs=(14, 18), alpha: float = 0.5) -> np.ndarray:
    """Softly pull both ankles toward their mean Y (treadmill / floor prior)."""
    w = np.asarray(world20, float).copy()
    ys = [w[i, 1] for i in ankle_idxs]
    target = float(np.mean(ys))
    for i in ankle_idxs:
        w[i, 1] = (1.0 - alpha) * w[i, 1] + alpha * target
        # toes follow ankles roughly
        toe = i + 1
        if toe < len(w):
            w[toe, 1] = w[i, 1] - 0.02
    return w
