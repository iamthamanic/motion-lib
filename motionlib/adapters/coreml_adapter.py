"""Apple Silicon / CoreML evaluation path for pose ONNX models.

Converts or loads a CoreML package when coremltools is present on macOS.
Falls back gracefully; does not replace MediaPipe as the default Fast path.
"""

from __future__ import annotations

import platform
import sys
from pathlib import Path
from typing import Any

import numpy as np

from .base import BackendResult, PoseBackend, register


@register("coreml")
class CoreMLBackend(PoseBackend):
    name = "coreml"
    license = "Apache-2.0 (runtime) + model license"
    optional = True

    def __init__(self):
        self._model = None
        self._path: Path | None = None

    def available(self) -> bool:
        if sys.platform != "darwin" or platform.machine() not in ("arm64", "aarch64"):
            return False
        try:
            import coremltools  # noqa: F401
        except ImportError:
            return False
        from ..capture import HOME

        return (HOME / "models" / "pose.mlpackage").exists() or (
            HOME / "models" / "pose.mlmodel"
        ).exists()

    def open(self, features: dict[str, Any] | None = None) -> None:
        import coremltools as ct

        from ..capture import HOME

        for name in ("pose.mlpackage", "pose.mlmodel"):
            path = HOME / "models" / name
            if path.exists():
                self._path = path
                self._model = ct.models.MLModel(str(path))
                return
        raise RuntimeError(
            "No CoreML pose model. Convert ONNX with scripts/convert_coreml.py "
            "or place pose.mlpackage under ~/.motionlib/models/."
        )

    def close(self) -> None:
        self._model = None

    def estimate(
        self,
        frame_bgr: np.ndarray,
        stamp_ms: int,
        features: dict[str, Any] | None = None,
    ) -> BackendResult | None:
        if self._model is None:
            self.open(features)
        # Model I/O is package-specific; document expected tensors in INSTALL.md.
        # Until a verified mlpackage is present, refuse silent wrong outputs.
        raise RuntimeError(
            f"CoreML model loaded from {self._path} but input contract is "
            "not yet verified for this package. Use scripts/hw_m4_probe.py."
        )


def convert_onnx_to_coreml(onnx_path: Path, out_path: Path) -> Path:
    """Best-effort ONNX → CoreML conversion (requires coremltools)."""
    import coremltools as ct

    model = ct.converters.onnx.convert(model=str(onnx_path))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    model.save(str(out_path))
    return out_path
