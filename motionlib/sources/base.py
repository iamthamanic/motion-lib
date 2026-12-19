"""Source connector protocol for lawful motion library ingest.

Purpose: shared download/manifest interfaces for CMU, 100STYLE, Quaternius, etc.
Location: motionlib/sources/base.py
"""

from __future__ import annotations

import hashlib
import json
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator

from ..license_gate import Provenance, build_provenance


@dataclass
class SourceItem:
    source: str
    original_id: str
    url: str | None
    license: str
    local_path: Path | None = None
    author: str = ""
    attribution: str = ""
    meta: dict[str, Any] = field(default_factory=dict)

    def provenance(self, checksum: str = "") -> Provenance:
        return build_provenance(
            source=self.source, original_id=self.original_id, license=self.license,
            author=self.author, attribution=self.attribution, checksum=checksum, **self.meta,
        )


@dataclass
class SourceReport:
    source: str
    available: int = 0
    downloaded: int = 0
    clips_identified: int = 0
    processed: int = 0
    duplicates: int = 0
    license_blocked: int = 0
    tech_failed: int = 0
    publishable: int = 0
    pending_visual_approval: int = 0
    quarantine: int = 0
    blocked_reason: str | None = None
    notes: list[str] = field(default_factory=list)
    items: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source, "available": self.available, "downloaded": self.downloaded,
            "clips_identified": self.clips_identified, "processed": self.processed,
            "duplicates": self.duplicates, "license_blocked": self.license_blocked,
            "tech_failed": self.tech_failed, "publishable": self.publishable,
            "pending_visual_approval": self.pending_visual_approval, "quarantine": self.quarantine,
            "blocked_reason": self.blocked_reason, "notes": self.notes, "items": self.items,
        }


def download(url: str, dest: Path, *, max_bytes: int = 512 * 1024**2) -> Path:
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "MotionLibBootstrap/1.0"})
    with urllib.request.urlopen(req, timeout=120) as r, dest.open("wb") as f:
        got = 0
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            got += len(chunk)
            if got > max_bytes:
                raise ValueError(f"download exceeds max_bytes={max_bytes}")
            f.write(chunk)
    return dest


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_yaml_config(path: Path) -> dict[str, Any]:
    text = Path(path).read_text(encoding="utf8")
    try:
        import yaml  # type: ignore
        return yaml.safe_load(text) or {}
    except ImportError:
        return json.loads(text)


class SourceConnector:
    name: str = "base"
    license_id: str = "unknown"

    def prepare_cache(self, cache_dir: Path) -> list[str]:
        """Optional: download/extract lawful archives into cache_dir before discover."""
        return []

    def discover(self, cache_dir: Path) -> Iterator[SourceItem]:
        raise NotImplementedError

    def fetch(self, item: SourceItem, cache_dir: Path) -> SourceItem:
        cache_dir = Path(cache_dir)
        if item.local_path and Path(item.local_path).is_file():
            return item
        if not item.url:
            raise ValueError(f"{item.original_id}: no url and no local_path")
        rel = item.meta.get("rel") or Path(item.url).name
        dest = cache_dir / self.name / rel
        if dest.is_file():
            item.local_path = dest
            return item
        download(item.url, dest)
        item.local_path = dest
        return item
