"""Camera motion reconstruction helpers (TRAM-style hooks + optical-flow path).

Full TRAM world-camera recovery needs optional assets (see adapters/tram_adapter.py).
This module turns per-frame affine shifts from capture into a coarse camera path
and documents the TRAM integration point.
"""

from __future__ import annotations

from typing import Any

import numpy as np


def affine_path(tracks: list[dict], fps: float) -> dict[str, Any]:
    """Integrate 2D affine camera estimates into a piecewise translation path."""
    path = []
    tx = ty = 0.0
    for i, fr in enumerate(tracks or []):
        cam = fr.get("camera")
        if cam and cam.get("affine"):
            m = np.asarray(cam["affine"], float)
            # Affine: [a b tx; c d ty]
            tx += float(m[0, 2])
            ty += float(m[1, 2])
            path.append(
                dict(
                    frame=i,
                    t=i / max(fps, 1e-6),
                    translation_px=[tx, ty],
                    inliers=cam.get("inliers"),
                    matrix=m.tolist(),
                )
            )
        else:
            path.append(dict(frame=i, t=i / max(fps, 1e-6), translation_px=[tx, ty]))
    return dict(
        method="optical_flow_affine",
        frames=path,
        note="Pixel-space camera proxy only. Use TRAM adapter for metric world cameras.",
    )


def tram_world_cameras_optional() -> dict[str, Any]:
    """Status of optional TRAM camera reconstruction."""
    from .adapters import get_backend

    b = get_backend("tram")
    return dict(
        available=b.available(),
        license=b.license,
        instructions="docs/INSTALL.md § TRAM",
    )
