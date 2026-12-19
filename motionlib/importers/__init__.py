"""Universal multi-format motion importers (FBX/BVH/GLB/BLEND/ASF-AMC/C3D/video).

Purpose: extract all clips from lawful source files into MotionLib-ready points.
Location: motionlib/importers/__init__.py
"""

from .base import ClipSpec, ExtractReport
from .extract import SUPPORTED, extract_file
from .bvh_native import points_to_motion, read_bvh

__all__ = [
    "ClipSpec",
    "ExtractReport",
    "SUPPORTED",
    "extract_file",
    "points_to_motion",
    "read_bvh",
]
