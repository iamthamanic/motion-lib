"""Pluggable pose backends (MediaPipe, RTMW3D, spatial, TRAM, CoreML)."""

from .base import BackendResult, PoseBackend, available_backends, get_backend

__all__ = [
    "BackendResult",
    "PoseBackend",
    "available_backends",
    "get_backend",
]
