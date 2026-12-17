"""Multi-source motion library connectors.

Purpose: CMU, 100STYLE, Quaternius, ACCAD, KinemIQ, Meshy, Mixamo (local).
Location: motionlib/sources/__init__.py
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .accad import ACCADSource
from .base import SourceConnector, SourceItem, SourceReport
from .cmu import CMUSource
from .kinemiq import KinemIQSource
from .meshy_api import MeshySource
from .mixamo_local import MixamoLocalSource
from .quaternius import QuaterniusSource
from .style100 import Style100Source

SOURCES: dict[str, type[SourceConnector]] = {
    "cmu": CMUSource,
    "100style": Style100Source,
    "quaternius": QuaterniusSource,
    "accad": ACCADSource,
    "kinemiq": KinemIQSource,
    "meshy": MeshySource,
    "mixamo": MixamoLocalSource,
}


def get_connector(name: str, **kwargs: Any) -> SourceConnector:
    key = name.strip().casefold()
    if key not in SOURCES:
        raise ValueError(f"Unknown source {name}; choose from {sorted(SOURCES)}")
    return SOURCES[key](**kwargs)


def list_sources() -> list[str]:
    return sorted(SOURCES)


__all__ = [
    "SOURCES",
    "SourceConnector",
    "SourceItem",
    "SourceReport",
    "get_connector",
    "list_sources",
    "CMUSource",
    "Style100Source",
    "QuaterniusSource",
    "ACCADSource",
    "KinemIQSource",
    "MeshySource",
    "MixamoLocalSource",
]
