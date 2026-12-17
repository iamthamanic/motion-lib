"""MediaPipe PoseLandmarker backend (Apache-2.0 models via Google distribution)."""

from __future__ import annotations

from typing import Any

import numpy as np

from .base import BackendResult, PoseBackend, register


@register("mediapipe")
class MediaPipeBackend(PoseBackend):
    name = "mediapipe"
    license = "Apache-2.0"
    optional = False

    def __init__(self):
        self._landmarker = None
        self._mp = None
        self._stack = None
        self._fast = False

    def available(self) -> bool:
        try:
            import mediapipe  # noqa: F401

            return True
        except ImportError:
            return False

    def open(self, features: dict[str, Any] | None = None) -> None:
        if self._landmarker is not None:
            return
        import contextlib

        import mediapipe as mp

        from ..capture import model

        features = features or {}
        self._mp = mp
        self._fast = bool(features.get("fast") or features.get("planar"))
        key = "pose" if self._fast else "heavy"
        v = mp.tasks.vision
        self._stack = contextlib.ExitStack()
        opts = v.PoseLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=model(key)),
            running_mode=v.RunningMode.VIDEO,
        )
        self._landmarker = self._stack.enter_context(
            v.PoseLandmarker.create_from_options(opts)
        )

    def close(self) -> None:
        if self._stack is not None:
            self._stack.close()
        self._landmarker = None
        self._stack = None

    def estimate(
        self,
        frame_bgr: np.ndarray,
        stamp_ms: int,
        features: dict[str, Any] | None = None,
    ) -> BackendResult | None:
        from ..capture import joints

        if self._landmarker is None:
            self.open(features)
        mp = self._mp
        h, w = frame_bgr.shape[:2]
        mi = mp.Image(
            image_format=mp.ImageFormat.SRGB,
            data=__import__("cv2").cvtColor(frame_bgr, __import__("cv2").COLOR_BGR2RGB),
        )
        res = self._landmarker.detect_for_video(mi, stamp_ms)
        if not res.pose_landmarks:
            return None
        lm = res.pose_landmarks[0]
        vis = float(
            np.mean(
                [
                    lm[j].visibility
                    for j in [11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28]
                ]
            )
        )
        world = joints(
            np.array([[p.x, -p.y, -p.z] for p in res.pose_world_landmarks[0]])
        )
        xy = joints(np.array([[p.x * w, p.y * h] for p in lm]))
        return BackendResult(
            points=world,
            xy_px=xy,
            visibility=vis,
            landmarks33=[[p.x, p.y, p.z, p.visibility] for p in lm],
            meta=dict(engine="mediapipe", model="full" if self._fast else "heavy"),
        )
