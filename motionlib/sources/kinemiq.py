"""KinemIQ free-game-animations + free mocap connector."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

from .base import SourceConnector, SourceItem
from .remote import itch_download_blocked_reason

OVERLAP_HINTS = ("mixamo", "cmu", "quaternius", "accad", "retarget")
ITCH_KINEMIQ = "https://kinemiq.itch.io/free-game-animations"


class KinemIQSource(SourceConnector):
    name = "kinemiq"
    license_id = "KinemIQ-Free"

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
        root = Path(cache_dir) / self.name
        if any(root.rglob("*.fbx")):
            return ["kinemiq cache already populated"]
        if not self.auto_download:
            return []
        return [
            f"SKIPPED auto-download: {itch_download_blocked_reason()}",
            f"Place lawful packs under {root} (primary {ITCH_KINEMIQ})",
        ]

    def discover(self, cache_dir: Path) -> Iterator[SourceItem]:
        root = self.local_root or (Path(cache_dir) / self.name)
        if not root.is_dir():
            return
        n = 0
        for path in sorted(root.rglob("*")):
            if path.suffix.lower() not in {".fbx", ".bvh", ".glb"}:
                continue
            low = str(path).casefold()
            overlaps = [h for h in OVERLAP_HINTS if h in low]
            yield SourceItem(
                source=self.name, original_id=f"kinemiq:{path.stem}", url=None,
                local_path=path, license=self.license_id, author="KinemIQ",
                attribution="KinemIQ free game animations / free mocap",
                meta={"overlap_hints": overlaps, "rel": str(path.relative_to(root))},
            )
            n += 1
            if self.max_files and n >= self.max_files:
                return
