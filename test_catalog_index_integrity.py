"""WP09 — mandatory library/index.json integrity (CI gate)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from motionlib import catalog
from motionlib.catalog_integrity import dedupe_index, merge_asset_rows, validate_index
from motionlib.quality_status import IMPORTED, PRODUCTION_READY, TECHNICALLY_VALIDATED

REPO_ROOT = Path(__file__).resolve().parent
LIBRARY = REPO_ROOT / "library"
INDEX_PATH = LIBRARY / "index.json"


class MergeRows(unittest.TestCase):
    def test_prefers_production_ready(self):
        rows = [
            {"id": "x", "quality_status": IMPORTED, "tags": ["a"], "files": ["motion.json"]},
            {"id": "x", "quality_status": PRODUCTION_READY, "tags": ["b"], "files": []},
            {"id": "x", "quality_status": TECHNICALLY_VALIDATED, "tags": [], "files": ["preview.mp4"]},
        ]
        merged = merge_asset_rows(rows)
        self.assertEqual(merged["quality_status"], PRODUCTION_READY)
        self.assertEqual(set(merged["tags"]), {"a", "b"})
        self.assertEqual(set(merged["files"]), {"motion.json", "preview.mp4"})

    def test_dedupe_index_count(self):
        idx = {
            "schema": catalog.SCHEMA,
            "count": 3,
            "assets": [
                {"id": "a", "quality_status": IMPORTED},
                {"id": "a", "quality_status": TECHNICALLY_VALIDATED},
                {"id": "b", "quality_status": IMPORTED},
            ],
        }
        fixed = dedupe_index(idx)
        self.assertEqual(fixed["count"], 2)
        self.assertEqual(len(fixed["assets"]), 2)
        self.assertEqual(fixed["assets"][0]["quality_status"], TECHNICALLY_VALIDATED)

    def test_validate_flags_duplicates_and_conflicts(self):
        idx = {
            "count": 2,
            "assets": [
                {"id": "a", "quality_status": IMPORTED, "fps": 30},
                {"id": "a", "quality_status": PRODUCTION_READY, "fps": 60},
            ],
        }
        errs = validate_index(idx)
        self.assertTrue(any("duplicate" in e for e in errs))
        self.assertTrue(any("conflicting quality_status" in e for e in errs))


@unittest.skipUnless(INDEX_PATH.is_file(), "library/index.json missing")
class LiveLibraryIndex(unittest.TestCase):
    def test_index_unique_ids_orphans_and_count(self):
        idx = catalog.load_index(INDEX_PATH)
        errs = validate_index(idx, LIBRARY)
        self.assertEqual(errs, [], "\n".join(errs[:30]))

    def test_rebuilt_index_matches_asset_dirs(self):
        built = catalog.build_index(LIBRARY, enrich=True)
        self.assertEqual(built["count"], len(built["assets"]))
        asset_dirs = {p.parent.name for p in (LIBRARY / "assets").glob("*/manifest.json")}
        index_ids = {a["id"] for a in built["assets"]}
        self.assertEqual(asset_dirs, index_ids)


if __name__ == "__main__":
    unittest.main()