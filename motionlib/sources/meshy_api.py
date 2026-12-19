"""Meshy official API connector — discover animation IDs, budget-gated export.

Purpose: list preset animations + optional task downloads when MESHY_API_KEY set.
Location: motionlib/sources/meshy_api.py
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Iterator

from .base import SourceConnector, SourceItem, download

MESHY_API = "https://api.meshy.ai"
DEFAULT_BUDGET_CREDITS = 0  # fail closed: no paid calls unless configured


class MeshySource(SourceConnector):
    name = "meshy"
    license_id = "Meshy-API"

    def __init__(
        self,
        *,
        max_animations: int | None = 50,
        max_files: int | None = None,
        budget_credits: int | None = None,
        search: str | None = None,
        category: str | None = None,
        download_clips: bool = False,
    ):
        self.max_animations = max_files if max_files is not None else max_animations
        self.budget_credits = (
            budget_credits
            if budget_credits is not None
            else int(os.getenv("MESHY_BUDGET_CREDITS", str(DEFAULT_BUDGET_CREDITS)))
        )
        self.search = search
        self.category = category
        self.download_clips = download_clips
        self._spent = 0

    def _key(self) -> str | None:
        return os.environ.get("MESHY_API_KEY")

    def _get(self, path: str, params: dict | None = None) -> Any:
        key = self._key()
        if not key:
            raise ValueError("MESHY_API_KEY not set")
        q = ("?" + urllib.parse.urlencode({k: v for k, v in (params or {}).items() if v})) if params else ""
        req = urllib.request.Request(
            MESHY_API + path + q,
            headers={
                "Authorization": "Bearer " + key,
                "User-Agent": "MotionLibBootstrap/1.0",
            },
        )
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)

    def discover(self, cache_dir: Path) -> Iterator[SourceItem]:
        cache_dir = Path(cache_dir)
        if not self._key():
            return
        # Free discovery: animation library catalog
        try:
            params = {}
            if self.search:
                params["search"] = self.search
            if self.category:
                params["category"] = self.category
            # Meshy public animations list endpoint (v1)
            data = self._get("/openapi/v1/animations", params or None)
        except Exception as e:
            # Persist error for report
            err = cache_dir / self.name / "discover_error.json"
            err.parent.mkdir(parents=True, exist_ok=True)
            err.write_text(json.dumps({"error": str(e)}))
            return

        items = data if isinstance(data, list) else data.get("animations") or data.get("result") or []
        n = 0
        for row in items:
            action_id = row.get("action_id") or row.get("id") or row.get("name")
            if not action_id:
                continue
            yield SourceItem(
                source=self.name,
                original_id=f"meshy:{action_id}",
                url=row.get("url") or row.get("fbx_url") or row.get("bvh_url"),
                license=self.license_id,
                author="Meshy",
                attribution="Meshy animation library / API",
                meta={
                    "action_id": action_id,
                    "name": row.get("name") or row.get("title"),
                    "category": row.get("category"),
                    "credits_estimate": 3,
                    "raw": {k: row[k] for k in row if k not in ("raw",)},
                },
            )
            n += 1
            if self.max_animations and n >= self.max_animations:
                break

    def fetch(self, item: SourceItem, cache_dir: Path) -> SourceItem:
        cache_dir = Path(cache_dir)
        if item.local_path and Path(item.local_path).is_file():
            return item
        if item.url and item.url.startswith("https://"):
            # Direct URL download may still be free; count 0 credits
            dest = cache_dir / self.name / f"{item.meta.get('action_id', item.original_id)}.fbx"
            if not dest.is_file():
                download(item.url, dest)
            item.local_path = dest
            return item
        if not self.download_clips:
            raise ValueError(
                f"{item.original_id}: no direct URL; set download_clips=True and budget"
            )
        # Paid animate/export path — only within budget
        cost = int(item.meta.get("credits_estimate") or 3)
        if self._spent + cost > self.budget_credits:
            raise ValueError(
                f"Meshy budget exceeded: spent={self._spent} need={cost} budget={self.budget_credits}"
            )
        # Without a rig_task_id we cannot call animate; document as blocked
        raise ValueError(
            "Meshy multi-clip export requires rig_task_id + approved budget; "
            "catalog discovery only in this run"
        )

    def budget_status(self) -> dict[str, Any]:
        return {
            "budget_credits": self.budget_credits,
            "spent_estimate": self._spent,
            "key_set": bool(self._key()),
        }
