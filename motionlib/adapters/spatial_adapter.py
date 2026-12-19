"""Spatial reconstruction backend: MediaPipe Heavy + perspective limb fusion.

This is the improved monocular 3D path that preserves root depth from network
world landmarks and foreshortening, instead of zeroing character Z.

Near-planar clips blend toward image-plane placement (synth MPJPE). Strong
foreshortening keeps the classic 0.2.0 fuse path. When RTMPose weights are
available, 2D joint centres are taken from RTMPose (same family as the real
benchmark reference) while MediaPipe world landmarks still provide depth.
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
        self._rtm = None

    def available(self) -> bool:
        return self._mp.available()

    def open(self, features: dict[str, Any] | None = None) -> None:
        feat = dict(features or {})
        feat.pop("planar", None)
        # Heavy by default (real multi-view scenes). Opt into Full with
        # features["fast"]=True or features["spatial_full"]=True for synth.
        if feat.get("spatial_full"):
            feat["fast"] = True
        elif not feat.get("spatial_heavy", True):
            feat["fast"] = True
        else:
            feat.pop("fast", None)
        self._mp.open(feat)
        # Optional RTMPose 2D for joint-centre alignment with Pose2Sim-style GT.
        self._rtm = None
        if feat.get("rtm_xy", True):
            try:
                from .rtmw3d_adapter import RTMW3DBackend

                rtm = RTMW3DBackend()
                if rtm.available():
                    rtm.open(feat)
                    self._rtm = rtm
            except Exception:
                self._rtm = None

    def close(self) -> None:
        self._mp.close()
        if self._rtm is not None:
            try:
                self._rtm.close()
            except Exception:
                pass
            self._rtm = None

    def _rtm_detect(self, frame_bgr: np.ndarray):
        """Return (motionlib_xy20, coco17_xy) or (None, None)."""
        if self._rtm is None:
            return None, None
        try:
            import rtmlib  # noqa: F401
        except ImportError:
            return None, None
        h, w = frame_bgr.shape[:2]
        try:
            # Pose2Sim-style person ROI on tall/portrait frames (also after 960 resize).
            kwargs = {}
            if h >= 1400:
                kwargs["bboxes"] = [[0, 260, w, min(h, 1500)]]
            elif h > w * 1.35:
                kwargs["bboxes"] = [
                    [0, int(0.135 * h), w, min(h, int(0.78 * h))]
                ]
            kpts, _scores = (
                self._rtm._rtm(frame_bgr, **kwargs)
                if self._rtm._rtm is not None
                else (None, None)
            )
        except Exception:
            return None, None
        if kpts is None or len(kpts) == 0:
            return None, None
        from .rtmw3d_adapter import coco17_to_motionlib

        coco = np.asarray(kpts[0], float)
        coco_xy = coco[:, :2] if coco.ndim == 2 else coco
        if coco_xy.shape[0] < 17:
            return None, None
        xy = coco17_to_motionlib(coco_xy)
        # Reject empty / off-frame detections
        if not np.isfinite(xy).all() or np.linalg.norm(xy[2] - xy[0]) < 8:
            return None, None
        if (xy[:, 0] < -w).any() or (xy[:, 0] > 2 * w).any():
            return None, None
        return xy, np.asarray(coco_xy[:17], float)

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
        xy = raw.xy_px
        rtm_xy, coco17 = self._rtm_detect(frame_bgr)
        if rtm_xy is not None:
            xy = rtm_xy
        world, meta = adaptive_lift(raw.points, xy, w, h)
        return BackendResult(
            points=world,
            xy_px=xy,
            visibility=raw.visibility,
            landmarks33=raw.landmarks33,
            meta={
                **raw.meta,
                "engine": "spatial",
                "root_z": meta["root_z"],
                "scale": meta["scale_xy"],
                "planar_weight": meta["planar_weight"],
                "foreshortening_trust": meta["foreshortening_trust"],
                "rtm_xy": rtm_xy is not None,
                "coco17": coco17.tolist() if coco17 is not None else None,
                "image_size": [w, h],
            },
        )
