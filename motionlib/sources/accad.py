"""ACCAD Open Motion Project connector (archives + metadata)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterator

from .base import SourceConnector, SourceItem


class ACCADSource(SourceConnector):
    name = "accad"
    license_id = "ACCAD-OMP"

    def __init__(self, local_root: Path | None = None, max_files: int | None = None):
        self.local_root = Path(local_root) if local_root else None
        self.max_files = max_files

    def discover(self, cache_dir: Path) -> Iterator[SourceItem]:
        root = self.local_root or (Path(cache_dir) / self.name)
        meta = {}
        meta_path = root / "metadata.json"
        if meta_path.is_file():
            meta = json.loads(meta_path.read_text(encoding="utf8"))
        if not root.is_dir():
            return
        n = 0
        for path in sorted(root.rglob("*")):
            if path.suffix.lower() not in {".bvh", ".c3d", ".amc"}:
                continue
            oid = path.stem
            info = (meta.get("clips") or {}).get(oid) or meta.get(oid) or {}
            yield SourceItem(
                source=self.name, original_id=f"accad:{oid}", url=info.get("url"),
                local_path=path, license=self.license_id,
                author=info.get("author") or "ACCAD",
                attribution=info.get("attribution") or "ACCAD Open Motion Project, Ohio State University",
                meta={"rel": str(path.relative_to(root)), **info},
            )
            n += 1
            if self.max_files and n >= self.max_files:
                return
