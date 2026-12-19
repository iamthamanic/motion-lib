"""WP03 quality gates: statuses, joint-jump enforcement, production selection."""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np

from motionlib.acceptance import FAIL, NOT_APPLICABLE, evaluate, from_validation
from motionlib import core
from motionlib.core import write_motion
from motionlib.golden import sample
from motionlib.quality_status import (
    FAIL as Q_FAIL,
    PRODUCTION_READY,
    SERIES_CANDIDATE,
    TECHNICALLY_VALIDATED,
    classify_quality_status,
    is_development_selectable,
    is_production_selectable,
    is_series_candidate_selectable,
    technical_checks,
)
from motionlib.tech_validate import measure_motion_acceptance, validate_asset, validate_package_integrity

BASE = Path("golden/00000000000a")


class QualityStatusTests(unittest.TestCase):
    def test_technical_pass_zero_jumps(self):
        v = {"jump_count": 0, "below_floor": [], "fk_max_error_m": 0.05}
        self.assertTrue(technical_checks(v)["passed"])
        self.assertEqual(
            classify_quality_status(v),
            TECHNICALLY_VALIDATED,
        )

    def test_technical_fail_jumps(self):
        v = {"jump_count": 2, "below_floor": []}
        self.assertEqual(classify_quality_status(v), Q_FAIL)

    def test_production_selectable_gate(self):
        self.assertFalse(is_production_selectable(TECHNICALLY_VALIDATED))
        self.assertTrue(is_production_selectable(PRODUCTION_READY))

    def test_development_selectable_gate(self):
        self.assertTrue(is_development_selectable(TECHNICALLY_VALIDATED))
        self.assertFalse(is_development_selectable(SERIES_CANDIDATE))

    def test_series_candidate_without_visual_approval(self):
        v = {"jump_count": 0, "below_floor": [], "fk_max_error_m": 0.05}
        pub = {"visual_review_required": True}
        self.assertEqual(
            classify_quality_status(v, publication=pub, acceptance_passed=True),
            SERIES_CANDIDATE,
        )
        self.assertTrue(is_series_candidate_selectable(SERIES_CANDIDATE))
        self.assertEqual(
            classify_quality_status(
                v, publication=pub, acceptance_passed=True, visual_approved=True
            ),
            PRODUCTION_READY,
        )


class CIEnforcementTests(unittest.TestCase):
    def test_unvalidated_library_asset_does_not_enforce_acceptance(self):
        with tempfile.TemporaryDirectory() as t:
            path = Path(t) / "pending"
            path.mkdir()
            root, q = sample(8)
            write_motion(path, "Pending", root, q, 24, {"kind": "test", "engine": "test"})
            v = core.read(path / "validation.json")
            v["status"] = "IMPORTED"
            core.save(path / "validation.json", v)
            m = core.read(path / "manifest.json")
            m["quality"] = v
            core.save(path / "manifest.json", m)
            row = validate_asset(path)
            self.assertFalse(row.get("acceptance_enforced"))


class JointJumpAcceptanceTests(unittest.TestCase):
    def test_needs_review_does_not_waive_jumps(self):
        """Regression: validate-motion must not mark jumps NOT_APPLICABLE for needs_review."""
        measured = from_validation({"status": "needs_review", "jump_count": 3})
        app = {}
        for k in (
            "hand_object_contact_mm",
            "unintended_penetration_mm",
            "person_id_swaps",
            "synthetic_3d_mpjpe_mm",
            "real_mono_mpjpe_mm",
            "real_multicam_mpjpe_mm",
        ):
            app[k] = NOT_APPLICABLE
        r = evaluate({"package_valid": True}, measured, applicability=app)
        self.assertEqual(r["status"], FAIL)
        row = [c for c in r["checks"] if c["metric"] == "implausible_joint_jumps"][0]
        self.assertEqual(row["status"], FAIL)

    def test_known_bad_motion_measured_fails(self):
        with tempfile.TemporaryDirectory() as t:
            path = Path(t) / "bad"
            path.mkdir()
            root, q = sample(12)
            root = np.asarray(root, float).copy()
            root[6] = root[5] + np.array([3.0, 0.0, 0.0])
            write_motion(path, "bad", root, q, 24, {"kind": "test"})
            row = measure_motion_acceptance(path)
            self.assertGreater(row["measured"]["implausible_joint_jumps"], 0)
            self.assertEqual(row["acceptance"]["status"], FAIL)

    def test_golden_package_integrity(self):
        with tempfile.TemporaryDirectory() as t:
            item = Path(t) / BASE.name
            shutil.copytree(BASE, item)
            pkg = validate_package_integrity(item)
            self.assertTrue(pkg["package_valid"])


if __name__ == "__main__":
    unittest.main()