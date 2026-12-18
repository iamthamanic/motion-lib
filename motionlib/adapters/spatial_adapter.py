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
        feat.pop("planar", None)
        # Full (pose) model: better in-plane XY for synth/near-planar clips.
        # Opt into Heavy with features["spatial_heavy"]=True for harder 3D scenes.
        if feat.get("spatial_heavy"):
            feat.pop("fast", None)
        else:
            feat["fast"] = True
        self._mp.open(feat)

    def close(self) -> None:
        self._mp.close()

    def estimate(
        self,
        frame_bgr: np.ndarray,
        stamp_ms: int,
        features: dict[str, Any] | None = None,
    ) -> BackendResult | None:
        from ..depth import adaptive_lift

        raw = self._mp.estimate(frame_bgr, stamp_ms, features)
        if raw is None or raw.xy_px is None:
            return None
        h, w = frame_bgr.shape[:2]
        world, meta = adaptive_lift(raw.points, raw.xy_px, w, h)
        return BackendResult(
            points=world,
            xy_px=raw.xy_px,
            visibility=raw.visibility,
            landmarks33=raw.landmarks33,
            meta={
                **raw.meta,
                "engine": "spatial",
                "root_z": meta["root_z"],
                "scale": meta["scale_xy"],
                "planar_weight": meta["planar_weight"],
                "foreshortening_trust": meta["foreshortening_trust"],
            },
        )
