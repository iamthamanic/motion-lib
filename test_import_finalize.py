"""WP06 import finalize + release manifest gates."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from motionlib.import_finalize import assess_asset, finalize_import_batch
from motionlib.license_gate import build_provenance
from motionlib.pipeline import process_source_file
from motionlib.release_manifest import build_release_manifest

BVH = Path(__file__).resolve().parent / "golden" / "bootstrap" / "minimal.bvh"


class TestImportFinalize(unittest.TestCase):
    def test_public_rig_can_publish(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "library"
            staging = root / "_import_staging" / "assets"
            staging.mkdir(parents=True)
            prov = build_provenance(source="test", original_id="minimal", license="CMU-MOCAP", checksum="abc", format="bvh")
            out = process_source_file(BVH, provenance=prov, dest_lib=staging, library_index_root=root, semantic=False, skip_duplicates=False, features={"allow_quarantine_process": True})
            aid = out["processed"][0]["id"]
            self.assertEqual(assess_asset(staging / aid)["decision"], "publish")
            fin = finalize_import_batch(root, import_report={"sources": {"test": {"items": [{"status": "ok", "result": out}]}}})
            self.assertEqual(fin["counts"]["published"], 1)

    def test_unknown_license_quarantined(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "library"
            staging = root / "_import_staging" / "assets"
            staging.mkdir(parents=True)
            prov = build_provenance(source="x", original_id="y", license="mystery", checksum="z")
            out = process_source_file(BVH, provenance=prov, dest_lib=staging, library_index_root=root, semantic=False, skip_duplicates=False, features={"allow_quarantine_process": True})
            aid = out["processed"][0]["id"]
            self.assertEqual(assess_asset(staging / aid)["decision"], "quarantine")
            fin = finalize_import_batch(root, candidate_ids=[aid])
            self.assertEqual(fin["counts"]["quarantined"], 1)


if __name__ == "__main__":
    unittest.main()