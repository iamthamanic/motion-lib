"""WP04 catalog enrichment + structured search tests."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from motionlib import catalog
from motionlib.catalog_enrich import enrich_asset_dir
from motionlib.quality_status import PRODUCTION_READY, TECHNICALLY_VALIDATED
from test_p0_production import BASE


class CatalogEnrich(unittest.TestCase):
    def test_enrich_demo_motion(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t) / BASE.name
            shutil.copytree(BASE, root)
            man = json.loads((root / "manifest.json").read_text())
            enr = enrich_asset_dir(root, man)
            self.assertEqual(enr["enrichment_status"], "ok")
            self.assertIn("intensity", enr)
            self.assertIn("start_pose", enr)
            self.assertIn("body_regions", enr)
            self.assertIsInstance(enr["loopability"]["loopable"], bool)

    def test_index_schema_v2(self):
        with tempfile.TemporaryDirectory() as t:
            lib = Path(t)
            assets = lib / "assets" / BASE.name
            shutil.copytree(BASE, assets)
            idx = catalog.build_index(lib)
            self.assertEqual(idx["schema"], catalog.SCHEMA)
            row = idx["assets"][0]
            self.assertIn("enrichment", row)
            self.assertIn("intensity", row)
            self.assertIn("motion_phases", row)


class CatalogSearch(unittest.TestCase):
    def _sample_index(self) -> dict:
        return {
            "schema": catalog.SCHEMA,
            "assets": [
                {
                    "id": "aaa",
                    "description": "walk forward",
                    "tags": ["walk", "locomotion"],
                    "quality_status": PRODUCTION_READY,
                    "duration_s": 2.0,
                    "intensity": 1.2,
                    "body_regions": ["lower_body"],
                    "root_motion": {"locomotion": True, "in_place": False},
                    "hands": {"wrist_motion_active": False, "has_finger_tracks": False},
                    "loopability": {"loopable": True},
                    "mirrorability": {"mirrorable": True},
                    "license": "CC0-1.0",
                },
                {
                    "id": "bbb",
                    "description": "wave hello",
                    "tags": ["gesture"],
                    "quality_status": TECHNICALLY_VALIDATED,
                    "duration_s": 1.0,
                    "intensity": 0.8,
                    "body_regions": ["upper_body", "hands"],
                    "root_motion": {"locomotion": False, "in_place": True},
                    "hands": {"wrist_motion_active": True, "has_finger_tracks": False},
                    "loopability": {"loopable": False},
                    "mirrorability": {"mirrorable": True},
                    "license": "unreviewed",
                },
            ],
        }

    def test_production_only_default(self):
        idx = self._sample_index()
        hits = catalog.search_index(idx, "walk", production_only=True)
        self.assertEqual([h["id"] for h in hits], ["aaa"])
        all_hits = catalog.search_index(idx, "", production_only=False)
        self.assertEqual(len(all_hits), 2)

    def test_structured_filters(self):
        idx = self._sample_index()
        flt = catalog.CatalogFilter(
            locomotion=True,
            min_intensity=1.0,
            production_only=False,
        )
        hits = catalog.search_index(idx, filters=flt)
        self.assertEqual([h["id"] for h in hits], ["aaa"])

        flt2 = catalog.CatalogFilter(has_hands=True, production_only=False)
        hits2 = catalog.search_index(idx, filters=flt2)
        self.assertEqual([h["id"] for h in hits2], ["bbb"])

    def test_quality_status_filter(self):
        idx = self._sample_index()
        flt = catalog.CatalogFilter(quality_status=[TECHNICALLY_VALIDATED])
        hits = catalog.search_index(idx, filters=flt)
        self.assertEqual([h["id"] for h in hits], ["bbb"])


if __name__ == "__main__":
    unittest.main()