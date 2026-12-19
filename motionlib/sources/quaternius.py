"""Quaternius Universal Animation Library 1 & 2 (free / CC0 packs only)."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

from .base import SourceConnector, SourceItem

FREE_PACKS = ("universal-animation-library", "universal-animation-library-2", "ual1", "ual2")


class QuaterniusSource(SourceConnector):
    name = "quaternius"
    license_id = "Quaternius-CC0"

    def __init__(self, local_root: Path | None = None, *, include_root_motion: bool = True,
                 max_files: int | None = None, allow_paid: bool = False):
        self.local_root = Path(local_root) if local_root else None
        self.include_root_motion = include_root_motion
        self.max_files = max_files
        self.allow_paid = allow_paid

    def discover(self, cache_dir: Path) -> Iterator[SourceItem]:
        root = self.local_root or (Path(cache_dir) / self.name)
        if not root.is_dir():
            return
        n = 0
        for path in sorted(root.rglob("*.fbx")):
            low = str(path).casefold()
            if not self.allow_paid and "paid" in low:
                continue
            is_rm = "rootmotion" in low or "root_motion" in low or "/rm/" in low
            if is_rm and not self.include_root_motion:
                continue
            pack = next((p for p in FREE_PACKS if p in low), "free")
            yield SourceItem(
                source=self.name, original_id=f"quaternius:{path.stem}", url=None,
                local_path=path, license=self.license_id, author="Quaternius",
                attribution="Quaternius Universal Animation Library (CC0)",
                meta={"pack": pack, "root_motion": is_rm, "rel": str(path.relative_to(root))},
            )
            n += 1
            if self.max_files and n >= self.max_files:
                return
