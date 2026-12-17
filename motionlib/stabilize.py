"""Temporal stabilization — reduce implausible frame-to-frame joint jumps."""

from __future__ import annotations

import numpy as np
from scipy.ndimage import gaussian_filter1d, median_filter


def clamp_velocity(pts: np.ndarray, fps: float, max_mps: float = 8.0) -> np.ndarray:
    """Limit per-joint step length so speed stays under max_mps (acceptance: 0 jumps)."""
    out = np.asarray(pts, float).copy()
    if len(out) < 2:
        return out
    max_step = max_mps / max(fps, 1e-3)
    for i in range(1, len(out)):
        delta = out[i] - out[i - 1]
        dist = np.linalg.norm(delta, axis=-1, keepdims=True)
        scale = np.minimum(1.0, max_step / np.maximum(dist, 1e-8))
        out[i] = out[i - 1] + delta * scale
    return out


def reject_outliers(pts: np.ndarray, fps: float, max_mps: float = 10.0) -> np.ndarray:
    """Replace isolated spikes with linear interpolation from neighbours."""
    out = np.asarray(pts, float).copy()
    n = len(out)
    if n < 3:
        return out
    steps = np.linalg.norm(np.diff(out, axis=0), axis=-1)
    bad = steps * fps > max_mps
    for j in range(out.shape[1]):
        for i in np.flatnonzero(bad[:, j]):
            # i is index into diff → frame i+1 is suspicious
            t = i + 1
            if t <= 0 or t >= n - 1:
                out[t, j] = out[t - 1, j]
                continue
            # If next step also huge, hold previous; else lerp
            out[t, j] = 0.5 * (out[t - 1, j] + out[t + 1, j])
    return out


def smooth_segments(
    pts: np.ndarray,
    boundaries: list[int] | None = None,
    sigma: float = 0.85,
    median_window: int = 0,
) -> np.ndarray:
    """Gaussian (and optional median) smooth within shot segments."""
    out = np.asarray(pts, float).copy()
    bounds = boundaries or [0, len(out)]
    if bounds[0] != 0:
        bounds = [0, *bounds]
    if bounds[-1] != len(out):
        bounds = [*bounds, len(out)]
    for start, stop in zip(bounds, bounds[1:]):
        if stop - start < 2:
            continue
        seg = out[start:stop]
        if median_window and median_window >= 3:
            w = median_window if median_window % 2 else median_window + 1
            seg = median_filter(seg, size=(w, 1, 1), mode="nearest")
        out[start:stop] = gaussian_filter1d(seg, sigma, axis=0)
    return out


def stabilize(
    pts: np.ndarray,
    fps: float,
    *,
    cut_frames: list[int] | None = None,
    max_mps: float | None = 8.0,
    sigma: float = 0.85,
    median_window: int = 3,
) -> np.ndarray:
    """Full Quality/Production temporal pipeline for joint trajectories."""
    boundaries = [0]
    for c in cut_frames or []:
        if 0 < c < len(pts):
            boundaries.append(c)
    boundaries.append(len(pts))
    out = reject_outliers(pts, fps, max_mps=max_mps * 1.25 if max_mps else 10.0)
    out = smooth_segments(out, boundaries, sigma=sigma, median_window=median_window)
    if max_mps is not None:
        out = clamp_velocity(out, fps, max_mps=max_mps)
    return out


def count_jumps(pts: np.ndarray, fps: float, limit_mps: float = 8.0) -> int:
    steps = np.linalg.norm(np.diff(pts, axis=0), axis=-1).max(axis=1)
    return int((steps * fps > limit_mps).sum())
