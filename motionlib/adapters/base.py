"""Pose backend protocol and registry. Backends are compared without rewriting the app."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable

import numpy as np


@dataclass
class BackendResult:
    """Normalized per-frame body estimate in MotionLib joint order (20 joints)."""

    points: np.ndarray  # (J, 3) metres, hip-relative preferred
    xy_px: np.ndarray | None = None  # (J, 2) image pixels
    visibility: float = 0.0
    landmarks33: list | None = None  # optional MediaPipe-style pose rows
    meta: dict[str, Any] = field(default_factory=dict)


class PoseBackend(ABC):
    """Common interface for MediaPipe / RTMW3D / spatial / TRAM / CoreML adapters."""

    name: str = "base"
    license: str = "unknown"
    optional: bool = False

    @abstractmethod
    def available(self) -> bool:
        """True when runtime deps and (if needed) weights are present."""

    @abstractmethod
    def open(self, features: dict[str, Any] | None = None) -> None:
        """Acquire models / sessions. Idempotent."""

    @abstractmethod
    def close(self) -> None:
        """Release resources."""

    @abstractmethod
    def estimate(
        self,
        frame_bgr: np.ndarray,
        stamp_ms: int,
        features: dict[str, Any] | None = None,
    ) -> BackendResult | None:
        """Return body joints for one frame, or None if no person."""

    def __enter__(self):
        self.open()
        return self

    def __exit__(self, *exc):
        self.close()
        return False


_REGISTRY: dict[str, Callable[[], PoseBackend]] = {}


def register(name: str):
    def deco(cls):
        _REGISTRY[name] = cls
        return cls

    return deco


def get_backend(name: str) -> PoseBackend:
    if name == "auto":
        for candidate in ("rtmw3d", "mediapipe", "spatial"):
            backend = get_backend(candidate)
            if backend.available():
                return backend
        raise RuntimeError("No pose backend available")
    # Lazy import to avoid circular deps and heavy imports at module load
    if name not in _REGISTRY:
        _load_builtins()
    if name not in _REGISTRY:
        raise KeyError(f"Unknown backend: {name}")
    return _REGISTRY[name]()


# Adapter presence ≠ working inference. Explicit maturity for honesty in CI/docs.
BACKEND_STATUS = {
    "mediapipe": "supported",
    "spatial": "supported",
    "rtmw3d": "experimental",  # needs ONNX weights; 3D lift approximate
    "tram": "experimental",  # optional; SMPL weights not bundled
    "coreml": "experimental",  # Apple Silicon path when mlpackage present
}


def available_backends() -> list[dict[str, Any]]:
    _load_builtins()
    rows = []
    for name, factory in sorted(_REGISTRY.items()):
        b = factory()
        status = BACKEND_STATUS.get(name, "experimental" if b.optional else "supported")
        rows.append(
            dict(
                name=name,
                license=b.license,
                optional=b.optional,
                available=bool(b.available()),
                status=status,
                note=(
                    "available=True means deps/weights detected — not a quality PASS"
                    if status == "experimental"
                    else None
                ),
            )
        )
    return rows


def _load_builtins() -> None:
    if _REGISTRY:
        return
    from . import coreml_adapter  # noqa: F401
    from . import mediapipe_adapter  # noqa: F401
    from . import rtmw3d_adapter  # noqa: F401
    from . import spatial_adapter  # noqa: F401
    from . import tram_adapter  # noqa: F401
