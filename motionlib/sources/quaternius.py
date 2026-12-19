"""Quaternius Universal Animation Library 1 & 2 (free / CC0 packs only)."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

from .base import SourceConnector, SourceItem
from .remote import download_file, fetch_quaternius_ual1_mirror, itch_download_blocked_reason

GLTF_MIRROR_ZIP = (
    "https://github.com/J-Ponzo/gltf-universal-animation-library/archive/refs/heads/main.zip"
)

FREE_PACKS = ("universal-animation-library", "universal-animation-library-2", "ual1", "ual2")
ITCH_UAL1 = "https://quaternius.itch.io/universal-animation-library"
ITCH_UAL2 = "https://quaternius.itch.io/universal-animation-library-2"


class QuaterniusSource(SourceConnector):
    name = "quaternius"
    license_id = "Quaternius-CC0"

    def __init__(
        self,
        local_root: Path | None = None,
        *,
        include_root_motion: bool = True,
        max_files: int | None = None,
        allow_paid: bool = False,
        auto_download: bool = True,
    ):
        self.local_root = Path(local_root) if local_root else None
        self.include_root_motion = include_root_motion
        self.max_files = max_files
        self.allow_paid = allow_paid
        self.auto_download = auto_download
        self._blocked_ual2: str | None = None

    def prepare_cache(self, cache_dir: Path) -> list[str]:
        if self.local_root and self.local_root.is_dir():
            return [f"using local_root {self.local_root}"]
        if not self.auto_download:
            return []
        root = Path(cache_dir) / self.name
        notes: list[str] = []
        gltf_root = root / "gltf-mirror"
        if not any(gltf_root.rglob("*.gltf")):
            archive = gltf_root / "main.zip"
            download_file(GLTF_MIRROR_ZIP, archive, max_bytes=64 * 1024**2)
            from .remote import extract_zip

            extract_zip(archive, gltf_root, marker=".main.extracted")
            notes.append(f"UAL1 glTF mirror {GLTF_MIRROR_ZIP} (primary {ITCH_UAL1})")
        if not any(root.rglob("*.fbx")):
            try:
                fetch_quaternius_ual1_mirror(root)
                notes.append("UAL1 combined FBX mirror (optional; glTF preferred)")
            except Exception as e:
                notes.append(f"UAL1 FBX mirror skipped: {e}")
        if not any("universal-animation-library-2" in str(p) for p in root.rglob("*.fbx")):
            self._blocked_ual2 = itch_download_blocked_reason()
            notes.append(f"UAL2 SKIPPED: {self._blocked_ual2} (primary {ITCH_UAL2})")
        return notes

    def discover(self, cache_dir: Path) -> Iterator[SourceItem]:
        root = self.local_root or (Path(cache_dir) / self.name)
        if not root.is_dir():
            return
        n = 0
        for path in sorted(list(root.rglob("*.gltf")) + list(root.rglob("*.fbx"))):
            low = str(path).casefold()
            if path.name == "UAL1_Standard.fbx":
                continue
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
