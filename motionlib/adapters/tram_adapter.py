"""TRAM-style body + camera in world coordinates (optional / pluggable).

TRAM itself is MIT; SMPL body model weights have a separate non-commercial
research license. This adapter never vendors SMPL. When tram + SMPL assets are
absent, available() is False and the pipeline continues without it.

Install docs: docs/INSTALL.md § TRAM
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .base import BackendResult, PoseBackend, register


@register("tram")
class TRAMBackend(PoseBackend):
    name = "tram"
    license = "MIT (TRAM) + SMPL license (weights, not bundled)"
    optional = True

    def __init__(self):
        self._ready = False
        self._camera_path: list[dict] = []

    def available(self) -> bool:
        try:
            import tram  # noqa: F401

            from ..capture import HOME

            return (HOME / "models" / "tram").is_dir()
        except ImportError:
            return False

    def open(self, features: dict[str, Any] | None = None) -> None:
        if not self.available():
            raise RuntimeError(
                "TRAM not installed or models missing. "
                "See docs/INSTALL.md — SMPL weights must be obtained separately."
            )
        self._ready = True
        self._camera_path = []

    def close(self) -> None:
        self._ready = False
        self._camera_path = []

    def estimate(
        self,
        frame_bgr: np.ndarray,
        stamp_ms: int,
        features: dict[str, Any] | None = None,
    ) -> BackendResult | None:
        if not self._ready:
            return None
        # Placeholder hook: real TRAM inference requires user-provided checkpoints.
        # Emit an empty result so callers can detect the missing-weight path.
        raise RuntimeError(
            "TRAM adapter is wired but no SMPL/TRAM checkpoint is configured. "
            "Place assets under ~/.motionlib/models/tram/ per docs/INSTALL.md."
        )

    def camera_trajectory(self) -> list[dict]:
        """Return accumulated camera poses (world) when TRAM ran successfully."""
        return list(self._camera_path)
