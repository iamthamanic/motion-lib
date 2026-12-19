"""100STYLE dataset connector (styles, transitions, direction variants)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterator

from .base import SourceConnector, SourceItem


class Style100Source(SourceConnector):
    name = "100style"
    license_id = "100STYLE"

    def __init__(self, local_root: Path | None = None, max_files: int | None = None):
        self.local_root = Path(local_root) if local_root else None
        self.max_files = max_files

    def discover(self, cache_dir: Path) -> Iterator[SourceItem]:
        root = self.local_root or (Path(cache_dir) / self.name)
        cuts = root / "frame_cuts.json"
        n = 0
        if cuts.is_file():
            data = json.loads(cuts.read_text(encoding="utf8"))
            items = data.get("clips") or data.get("cuts") or data if isinstance(data, list) else []
            if isinstance(data, dict) and isinstance(data.get("clips"), dict):
                for fname, clips in data["clips"].items():
                    for c in clips:
                        path = root / fname
                        oid = f"{Path(fname).stem}:{c.get('name', c.get('start'))}"
                        yield SourceItem(
                            source=self.name, original_id=f"100style:{oid}", url=None,
                            local_path=path if path.is_file() else None, license=self.license_id,
                            author="Ian Mason et al.", attribution="100STYLE dataset",
                            meta={"frame_cut": c, "file": fname},
                        )
                        n += 1
                        if self.max_files and n >= self.max_files:
                            return
                return
            for c in (items if isinstance(items, list) else []):
                yield SourceItem(
                    source=self.name, original_id=f"100style:{c.get('id', n)}",
                    url=c.get("url"), local_path=Path(c["path"]) if c.get("path") else None,
                    license=self.license_id, author="Ian Mason et al.", attribution="100STYLE dataset",
                    meta={"frame_cut": c},
                )
                n += 1
                if self.max_files and n >= self.max_files:
                    return
            return
        if root.is_dir():
            for path in sorted(root.rglob("*")):
                if path.suffix.lower() in {".bvh", ".fbx", ".npy"}:
                    yield SourceItem(
                        source=self.name, original_id=f"100style:{path.stem}", url=None,
                        local_path=path, license=self.license_id, author="Ian Mason et al.",
                        attribution="100STYLE dataset",
                        meta={"note": "no frame_cuts.json — whole file as one clip"},
                    )
                    n += 1
                    if self.max_files and n >= self.max_files:
                        return
