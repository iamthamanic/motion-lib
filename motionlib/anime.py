"""Anime / cartoon detection testing harness (heuristic, no proprietary models)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import cv2
import numpy as np


def _sample_frames(src: Path, n: int = 8) -> list[np.ndarray]:
    cap = cv2.VideoCapture(str(src))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
    frames = []
    try:
        for i in np.linspace(0, max(0, total - 1), n):
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))
            ok, im = cap.read()
            if ok:
                frames.append(im)
    finally:
        cap.release()
    return frames


def edge_flatness_score(image_bgr: np.ndarray) -> dict[str, float]:
    """Cartoon/anime cues: large flat color regions + strong ink-like edges."""
    small = cv2.resize(image_bgr, (256, 256))
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 80, 160)
    edge_density = float(edges.mean() / 255)
    # Color quantization roughness
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv], [0], None, [32], [0, 180])
    hist = hist / max(1, hist.sum())
    entropy = float(-(hist[hist > 0] * np.log(hist[hist > 0])).sum())
    # Bilateral residual — flat regions survive smoothing
    smooth = cv2.bilateralFilter(small, 7, 50, 50)
    residual = float(np.mean(np.abs(small.astype(float) - smooth.astype(float))))
    # Higher edge density + lower residual → more anime-like
    score = float(np.clip(1.4 * edge_density + 0.02 * (12 - residual) - 0.05 * entropy, 0, 1))
    return dict(
        edge_density=edge_density,
        color_entropy=entropy,
        bilateral_residual=residual,
        anime_score=score,
    )


def detect_anime_style(src: Path) -> dict[str, Any]:
    """Return aggregate anime/cartoon likelihood for a video (testing harness)."""
    frames = _sample_frames(src)
    if not frames:
        return dict(anime_score=0.0, label="unknown", frames=0)
    rows = [edge_flatness_score(f) for f in frames]
    score = float(np.mean([r["anime_score"] for r in rows]))
    label = "anime_or_cartoon" if score >= 0.55 else "live_action_likely"
    return dict(
        anime_score=score,
        label=label,
        frames=len(frames),
        per_frame=rows,
        note="Heuristic only — use for routing tests, not production classification.",
    )
