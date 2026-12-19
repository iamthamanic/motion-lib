"""Clip extraction contracts for the universal motion importer.

Purpose: shared types for multi-format / multi-clip ingest into MotionLib assets.
Location: motionlib/importers/base.py
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class ClipSpec:
    """One extracted animation clip ready for normalize → write_motion."""

    name: str
    points: Any  # np.ndarray (frames, joints, 3) when mapped
    fps: float
    source_format: str
    bone_names: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)
    mapped: bool = False


@dataclass
class ExtractReport:
    path: Path
    format: str
    clips: list[ClipSpec]
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return bool(self.clips) and not self.errors
