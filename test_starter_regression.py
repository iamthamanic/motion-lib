"""WP07 starter catalog selection + regression harness tests."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from motionlib.retarget import combine_motions
from motionlib.starter_catalog import (
    PRIORITY_ROLES,
    REGRESSION_AXES,
    build_starter_catalog,
    run_starter_regression,
    select_starter_entries,
    write_starter_catalog,
)

LIBRARY = Path("library")
INDEX = LIBRARY / "index.json"
SMALL = Path("rig_profiles/small-rig.json")
TALL = Path("rig_profiles/tall-rig.json")


@unittest.skipUnless(INDEX.is_file(), "library/index.json required")
class StarterCatalogTests(unittest.TestCase):
    def test_select_covers_priority_roles(self):
        index = json.loads(INDEX.read_text(encoding="utf8"))
        entries = select_starter_entries(index, library_root=LIBRARY)
        roles = {e.role for e in entries}
        for role in PRIORITY_ROLES:
            self.assertIn(role, roles, f"missing starter role {role}")
        self.assertIn("00000000000a", {e.motion_id for e in entries if e.role == "wave"})

    def test_regression_axes_subset(self):
        index = json.loads(INDEX.read_text(encoding="utf8"))
        for e in select_starter_entries(index, library_root=LIBRARY):
            self.assertTrue(set(e.regression_axes) <= set(REGRESSION_AXES))

    def test_build_and_write_catalog(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "starter-catalog.json"
            write_starter_catalog(LIBRARY, out=out)
            doc = json.loads(out.read_text(encoding="utf8"))
            self.assertGreaterEqual(doc["count"], len(PRIORITY_ROLES))
            self.assertIn("ik_fk", doc["axes_covered"])


@unittest.skipUnless(
    INDEX.is_file() and SMALL.is_file() and TALL.is_file(),
    "library + rig profiles required",
)
class StarterRegressionHarnessTests(unittest.TestCase):
    def test_harness_all_entries_pass_package_and_tech_or_pin(self):
        doc = build_starter_catalog(LIBRARY)
        report = run_starter_regression(
            doc, library_root=LIBRARY, rig_profiles=[SMALL, TALL]
        )
        self.assertGreater(report["count"], 0)
        self.assertEqual(report["failed"], 0, report["results"])
        retarget_rows = [
            r for r in report["results"] if r["checks"].get("retargeting")
        ]
        self.assertGreater(len(retarget_rows), 0)
        for r in retarget_rows:
            mono = r["checks"]["retargeting"].get("wrist_span_monotonic")
            if mono is not None:
                self.assertTrue(mono)

    def test_motion_transition_combine_smoke(self):
        golden = Path("golden/00000000000a/motion.json")
        self.assertTrue(golden.is_file())
        motion = json.loads(golden.read_text(encoding="utf8"))
        n = len(motion["root"])
        combo = combine_motions(motion, motion)
        self.assertEqual(combo["frames"], n * 2)


if __name__ == "__main__":
    unittest.main()