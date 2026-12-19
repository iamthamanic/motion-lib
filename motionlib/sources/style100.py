"""100STYLE dataset connector (styles, transitions, direction variants)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterator

from .base import SourceConnector, SourceItem
from .remote import fetch_zenodo_zip

ZENODO_RECORD = "8127870"
ZENODO_ZIP = "100STYLE.zip"


class Style100Source(SourceConnector):
    name = "100style"
    license_id = "100STYLE"

    def __init__(
        self,
        local_root: Path | None = None,
        max_files: int | None = None,
        *,
        auto_download: bool = True,
    ):
        self.local_root = Path(local_root) if local_root else None
        self.max_files = max_files
        self.auto_download = auto_download

    def prepare_cache(self, cache_dir: Path) -> list[str]:
        if self.local_root and self.local_root.is_dir():
            return [f"using local_root {self.local_root}"]
        if not self.auto_download:
            return []
        root = Path(cache_dir) / self.name
        if any(root.rglob("*.bvh")):
            return ["100style cache already populated"]
        notes = ["fetching Zenodo 100STYLE.zip"]
        fetch_zenodo_zip(ZENODO_RECORD, ZENODO_ZIP, root)
        notes.append(f"extracted under {root}/extracted")
        return notes

    def discover(self, cache_dir: Path) -> Iterator[SourceItem]:
        root = self.local_root or (Path(cache_dir) / self.name)
        extracted = root / "extracted"
        scan_root = extracted if extracted.is_dir() else root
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
        if scan_root.is_dir():
            for path in sorted(scan_root.rglob("*")):
                if path.suffix.lower() in {".bvh", ".fbx"}:
                    yield SourceItem(
                        source=self.name, original_id=f"100style:{path.stem}", url=None,
                        local_path=path, license=self.license_id, author="Ian Mason et al.",
                        attribution="100STYLE dataset",
                        meta={"note": "no frame_cuts.json — whole file as one clip"},
                    )
                    n += 1
                    if self.max_files and n >= self.max_files:
                        return
