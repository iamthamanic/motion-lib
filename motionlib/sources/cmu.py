"""CMU Motion Capture — BVH via una-dinosauria/cmu-mocap (do NOT crawl mocap.cs.cmu.edu)."""

from __future__ import annotations

import json
import urllib.request
from pathlib import Path
from typing import Iterator

from .base import SourceConnector, SourceItem

RAW_BASE = "https://raw.githubusercontent.com/una-dinosauria/cmu-mocap/master"


class CMUSource(SourceConnector):
    name = "cmu"
    license_id = "CMU-MOCAP"

    def __init__(self, *, subjects: list[str] | None = None, max_files: int | None = None):
        self.subjects = subjects
        self.max_files = max_files

    def discover(self, cache_dir: Path) -> Iterator[SourceItem]:
        cache_dir = Path(cache_dir)
        manifest = cache_dir / self.name / "discover.json"
        files = self._list_bvh(manifest)
        n = 0
        for rel in files:
            if self.subjects and not any(s in rel for s in self.subjects):
                continue
            url = f"{RAW_BASE}/{rel}" if not rel.startswith("http") else rel
            oid = Path(rel).stem
            yield SourceItem(
                source=self.name, original_id=f"cmu:{oid}", url=url,
                license=self.license_id, author="CMU Graphics Lab",
                attribution="CMU Graphics Lab Motion Capture Database", meta={"rel": rel},
            )
            n += 1
            if self.max_files and n >= self.max_files:
                break

    def _list_bvh(self, manifest: Path) -> list[str]:
        if manifest.is_file():
            return json.loads(manifest.read_text())["files"]
        files: list[str] = []
        try:
            req = urllib.request.Request(
                "https://api.github.com/repos/una-dinosauria/cmu-mocap/git/trees/master?recursive=1",
                headers={"User-Agent": "MotionLibBootstrap/1.0", "Accept": "application/vnd.github+json"},
            )
            with urllib.request.urlopen(req, timeout=60) as r:
                tree = json.load(r)
            for node in tree.get("tree") or []:
                path = node.get("path") or ""
                if path.lower().endswith(".bvh") and node.get("type") == "blob":
                    files.append(path)
        except Exception:
            files = []
        manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest.write_text(json.dumps({"files": files, "count": len(files)}, indent=2))
        return files
