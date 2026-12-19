"""WP11 agent usability: quality audit + catalog search paths."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from motionlib import catalog
from motionlib.catalog_quality import audit_library, quality_status_counts
from motionlib.quality_status import PRODUCTION_READY, TECHNICALLY_VALIDATED


class CatalogSearchPaths(unittest.TestCase):
    def _idx(self):
        return {
            "schema": catalog.SCHEMA,
            "assets": [
                {"id": "prod", "description": "released walk", "quality_status": PRODUCTION_READY},
                {
                    "id": "dev",
                    "description": "validated wave",
                    "quality_status": TECHNICALLY_VALIDATED,
                    "body_regions": ["hands"],
                    "intensity": 0.5,
                    "duration_s": 2.0,
                },
                {"id": "fail", "description": "broken", "quality_status": "FAIL"},
            ],
        }

    def test_production_path_default_empty_without_production_ready(self):
        hits = catalog.search_index(self._idx(), "walk", production_only=True)
        self.assertEqual([h["id"] for h in hits], ["prod"])

    def test_dev_filter_via_quality_status(self):
        flt = catalog.CatalogFilter(quality_status=[TECHNICALLY_VALIDATED], production_only=False)
        hits = catalog.search_index(self._idx(), "wave", filters=flt)
        self.assertEqual([h["id"] for h in hits], ["dev"])


class QualityAuditSmoke(unittest.TestCase):
    def test_audit_golden_subset(self):
        root = Path(__file__).resolve().parent
        lib = root / "library"
        if not (lib / "assets").is_dir():
            self.skipTest("library/assets missing")
        report = audit_library(lib, write=False, rebuild_index=False)
        self.assertEqual(report["asset_count"], len(list((lib / "assets").glob("*/manifest.json"))))
        self.assertIn("counts_by_status", report)
        counts = report["counts_by_status"]
        self.assertGreater(counts.get(TECHNICALLY_VALIDATED, 0), 0)
        # No invented production-ready without human visual_approved.
        self.assertEqual(counts.get(PRODUCTION_READY, 0), 0)


@unittest.skipUnless(Path("library/index.json").is_file(), "library index missing")
class LiveIndexAfterWp11(unittest.TestCase):
    def test_index_count_matches_assets(self):
        idx = catalog.load_index(Path("library/index.json"))
        self.assertEqual(idx["count"], len(idx["assets"]))

    def test_stats_helper(self):
        idx = catalog.load_index(Path("library/index.json"))
        counts = quality_status_counts(idx)
        self.assertEqual(sum(counts.values()), idx["count"])


if __name__ == "__main__":
    unittest.main()