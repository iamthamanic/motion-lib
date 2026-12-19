"""Mixamo batch import — lawfully already-downloaded FBX only (no auth bypass).

Purpose: private-archive ingest of local Mixamo FBX; never scrape or automate login.
Location: motionlib/sources/mixamo_local.py
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

from .base import SourceConnector, SourceItem


class MixamoLocalSource(SourceConnector):
    name = "mixamo"
    license_id = "Mixamo-Restricted"

    def __init__(self, local_root: Path | None = None, max_files: int | None = None):
        self.local_root = Path(local_root) if local_root else None
        self.max_files = max_files

    def discover(self, cache_dir: Path) -> Iterator[SourceItem]:
        # Default: private/mixamo or cache/mixamo — never download from Adobe
        candidates = []
        if self.local_root:
            candidates.append(Path(self.local_root))
        candidates.extend(
            [
                Path(cache_dir) / self.name,
                Path("private") / "mixamo",
                Path.home() / ".motionlib" / "private" / "mixamo",
            ]
        )
        root = next((p for p in candidates if p.is_dir()), None)
        if root is None:
            return
        n = 0
        for path in sorted(root.rglob("*.fbx")):
            yield SourceItem(
                source=self.name,
                original_id=f"mixamo:{path.stem}",
                url=None,
                local_path=path,
                license=self.license_id,
                author="Adobe Mixamo",
                attribution="Mixamo — private archive only; no redistribution",
                meta={
                    "rel": str(path.relative_to(root)),
                    "publish": "private",
                },
            )
            n += 1
            if self.max_files and n >= self.max_files:
                return
