"""Spatial reconstruction backend: MediaPipe Heavy + perspective limb fusion.

This is the improved monocular 3D path that preserves root depth from network
world landmarks and foreshortening, instead of zeroing character Z.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .base import BackendResult, PoseBackend, register
from .mediapipe_adapter import MediaPipeBackend


@register("spatial")
class SpatialBackend(PoseBackend):
    name = "spatial"
    license = "Apache-2.0"
    optional = False

    def __init__(self):
        self._mp = MediaPipeBackend()

    def available(self) -> bool:
        return self._mp.available()

    def open(self, features: dict[str, Any] | None = None) -> None:
        feat = dict(features or {})
        feat.pop("fast", None)
        feat.pop("planar", None)
        self._mp.open(feat)

    def close(self) -> None:
        self._mp.close()

    def estimate(
        self,
        frame_bgr: np.ndarray,
        stamp_ms: int,
        features: dict[str, Any] | None = None,
    ) -> BackendResult | None:
        from ..depth import fuse, root_depth_from_perspective

        raw = self._mp.estimate(frame_bgr, stamp_ms, features)
        if raw is None or raw.xy_px is None:
            return None
        fused, scale = fuse(raw.points, raw.xy_px)
        h, w = frame_bgr.shape[:2]
        # Preserve network-relative limb depth; estimate root Z from perspective
        z_root = root_depth_from_perspective(raw.points, raw.xy_px, w, h)
        hip_xy = [
            (raw.xy_px[0, 0] - w / 2) * scale,
            (h / 2 - raw.xy_px[0, 1]) * scale,
            z_root,
        ]
        world = fused - fused[0] + hip_xy
        return BackendResult(
            points=world,
            xy_px=raw.xy_px,
            visibility=raw.visibility,
            landmarks33=raw.landmarks33,
            meta={**raw.meta, "engine": "spatial", "root_z": float(z_root), "scale": float(scale)},
        )
