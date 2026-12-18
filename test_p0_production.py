"""Regression tests for P0 production readiness (#1, #2).

- manifest.json must never include its own checksum
- acceptance fail-closed + PASS/FAIL/NOT_TESTED/NOT_APPLICABLE
- community export→import preserves canonical motion data
"""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import numpy as np

from motionlib import community, core
from motionlib.acceptance import (
    FAIL,
    NOT_APPLICABLE,
    NOT_TESTED,
    PASS,
    applicability_from_validation,
    evaluate,
    from_validation,
)
from motionlib.golden import sample
from motionlib.rig import fk

BASE = Path("golden/00000000000a")


class ManifestChecksum(unittest.TestCase):
    def test_file_digests_excludes_manifest(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t)
            (p / "motion.json").write_text("{}")
            (p / "manifest.json").write_text('{"id":"x"}')
            digests = core.file_digests(p)
            self.assertNotIn("manifest.json", digests)
            self.assertIn("motion.json", digests)

    def test_validate_rejects_self_checksum(self):
        with tempfile.TemporaryDirectory() as t:
            item = Path(t) / BASE.name
            shutil.copytree(BASE, item)
            m = core.read(item / "manifest.json")
            m["files"]["manifest.json"] = "0" * 64
            core.save(item / "manifest.json", m)
            with self.assertRaises(ValueError) as ctx:
                core.validate(item)
            self.assertIn("manifest", str(ctx.exception).lower())

    def test_write_motion_manifest_has_no_self_hash(self):
        with tempfile.TemporaryDirectory() as t:
            path = Path(t) / "abcdef012345"
            path.mkdir()
            root, q = sample(9)
            m = core.write_motion(
                path, "Test", root, q, 24, dict(kind="test"), features={}
            )
            self.assertNotIn("manifest.json", m["files"])
            core.validate(path)

    def test_production_storypipe_hook_regen_excludes_manifest(self):
        """Reproduce production-mode bug: re-hash after storypipe-hook must exclude manifest."""
        with tempfile.TemporaryDirectory() as t:
            path = Path(t) / "abcdef012345"
            path.mkdir()
            root, q = sample(9)
            core.write_motion(path, "Hook", root, q, 24, dict(kind="test"))
            from motionlib.storypipe import render_hook_manifest

            core.save(path / "storypipe-hook.json", render_hook_manifest(path=path))
            m = core.read(path / "manifest.json")
            # Bug pattern (must not be used): hash every file including manifest
            buggy = {f.name: core.digest(f) for f in path.iterdir() if f.is_file()}
            self.assertIn("manifest.json", buggy)
            # Fixed path
            m["files"] = core.file_digests(path)
            self.assertNotIn("manifest.json", m["files"])
            self.assertIn("storypipe-hook.json", m["files"])
            core.save(path / "manifest.json", m)
            core.validate(path)  # must succeed after fixed re-hash


class AcceptanceFailClosed(unittest.TestCase):
    def test_missing_required_never_pass(self):
        r = evaluate({}, {})
        self.assertFalse(r["passed"])
        self.assertEqual(r["status"], FAIL)
        missing = [c for c in r["checks"] if c.get("reason") == "missing_required_metric"]
        self.assertGreaterEqual(len(missing), 1)

    def test_statuses_vocabulary(self):
        r = evaluate({}, {})
        self.assertEqual(r["statuses"], [PASS, FAIL, NOT_TESTED, NOT_APPLICABLE])

    def test_full_pass_when_all_measured(self):
        measured = {
            "synthetic_3d_mpjpe_mm": 9.0,
            "real_mono_mpjpe_mm": 40.0,
            "real_multicam_mpjpe_mm": 20.0,
            "hand_object_contact_mm": 1.0,
            "unintended_penetration_mm": 0.5,
            "person_id_swaps": 0,
            "implausible_joint_jumps": 0,
        }
        r = evaluate({"package_valid": True}, measured)
        self.assertTrue(r["passed"])
        self.assertEqual(r["status"], PASS)

    def test_not_applicable_waives_required(self):
        measured = {
            "implausible_joint_jumps": 0,
            "person_id_swaps": 0,
            "synthetic_3d_mpjpe_mm": 5.0,
            "real_mono_mpjpe_mm": 10.0,
            "real_multicam_mpjpe_mm": 10.0,
        }
        app = {
            "hand_object_contact_mm": NOT_APPLICABLE,
            "unintended_penetration_mm": NOT_APPLICABLE,
        }
        r = evaluate({}, measured, applicability=app)
        self.assertEqual(r["status"], PASS)
        self.assertTrue(r["passed"])

    def test_external_gt_absent_is_not_tested(self):
        measured = {
            "implausible_joint_jumps": 0,
            "hand_object_contact_mm": 1.0,
            "unintended_penetration_mm": 0.5,
            "person_id_swaps": 0,
        }
        r = evaluate({}, measured)
        self.assertFalse(r["passed"])
        self.assertEqual(r["status"], NOT_TESTED)
        gt = [c for c in r["checks"] if c["metric"] == "real_mono_mpjpe_mm"]
        self.assertEqual(gt[0]["status"], NOT_TESTED)

    def test_metric_fail(self):
        measured = {
            "synthetic_3d_mpjpe_mm": 50.0,
            "real_mono_mpjpe_mm": 40.0,
            "real_multicam_mpjpe_mm": 20.0,
            "hand_object_contact_mm": 1.0,
            "unintended_penetration_mm": 0.5,
            "person_id_swaps": 0,
            "implausible_joint_jumps": 0,
        }
        r = evaluate({}, measured)
        self.assertEqual(r["status"], FAIL)
        self.assertFalse(r["passed"])

    def test_cli_exit_codes(self):
        from motionlib import cli

        with tempfile.TemporaryDirectory() as t:
            lib = Path(t) / "library"
            item = lib / BASE.name
            shutil.copytree(BASE, item)
            # Patch validation to include measured required + leave GT empty → NOT_TESTED → 2
            q = core.read(item / "validation.json")
            q.update(
                jump_count=0,
                contact_error_m=0.001,
                max_penetration_m=0.0005,
                id_swaps=0,
            )
            core.save(item / "validation.json", q)
            prev = core.LIB
            core.LIB = lib
            try:
                with patch("sys.argv", ["motionlib", "acceptance", BASE.name]):
                    with patch("sys.stdout"), patch("sys.stderr"):
                        with self.assertRaises(SystemExit) as ctx:
                            cli.main()
                        self.assertEqual(ctx.exception.code, 2)
            finally:
                core.LIB = prev


class CommunityRoundtrip(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = Path(tmp.name)
        prev_core, prev_com = core.LIB, community.LIB
        self.addCleanup(setattr, core, "LIB", prev_core)
        self.addCleanup(setattr, community, "LIB", prev_com)
        core.LIB = self.p / "library"
        community.LIB = self.p / "dest"
        core.LIB.mkdir(parents=True)
        self.item = core.LIB / BASE.name
        shutil.copytree(BASE, self.item)

    def test_legacy_roundtrip_motion_json(self):
        """Existing golden packages still export/import without data loss on motion.json."""
        before = (self.item / "motion.json").read_bytes()
        contacts_before = (self.item / "contacts.json").read_bytes()
        zip_path = self.p / f"{BASE.name}.zip"
        core.pack(BASE.name, zip_path, "CC-BY-4.0", "Roundtrip Tester")
        with zipfile.ZipFile(zip_path) as z:
            self.assertNotIn("manifest.json", json.loads(z.read("manifest.json")).get("files", {}))
        installed = community.install(zip_path)
        dest = community.LIB / installed["id"]
        self.assertEqual((dest / "motion.json").read_bytes(), before)
        self.assertEqual((dest / "contacts.json").read_bytes(), contacts_before)
        core.validate(dest)

    def test_full_canonical_roundtrip_with_hands_face(self):
        hands = {
            "version": "0.4",
            "frames": [{"Left": [[0, 1, 0]] * 21, "Right": [[0, 1, 0]] * 21}],
        }
        face = {"version": "0.4", "frames": [{"mouthSmileLeft": 0.2}]}
        ref = {
            "version": "0.1",
            "frames": [
                {
                    "t_ms": 0,
                    "joints": {"Hips": {"xyz": [0, 1, 0], "confidence": 0.9}},
                }
            ],
        }
        core.save(self.item / "hands.json", hands)
        core.save(self.item / "face.json", face)
        core.save(self.item / "reference.json", ref)
        m = core.read(self.item / "manifest.json")
        m["files"] = core.file_digests(self.item)
        core.save(self.item / "manifest.json", m)
        core.validate(self.item)

        zip_path = self.p / f"{BASE.name}.zip"
        core.pack(BASE.name, zip_path, "CC0-1.0", "Hands Face Credit")
        with zipfile.ZipFile(zip_path) as z:
            names = set(z.namelist())
            self.assertIn("hands.json", names)
            self.assertIn("face.json", names)
            self.assertIn("reference.json", names)
            self.assertEqual(json.loads(z.read("hands.json")), hands)
            self.assertEqual(json.loads(z.read("face.json")), face)

        installed = community.install(zip_path)
        dest = community.LIB / installed["id"]
        self.assertEqual(core.read(dest / "hands.json"), hands)
        self.assertEqual(core.read(dest / "face.json"), face)
        self.assertEqual(core.read(dest / "reference.json"), ref)
        before_motion = json.loads((self.item / "motion.json").read_text())
        after_motion = core.read(dest / "motion.json")
        np.testing.assert_allclose(
            after_motion["root"], before_motion["root"], atol=1e-7
        )
        np.testing.assert_allclose(
            after_motion["rotations"], before_motion["rotations"], atol=1e-7
        )


class CatalogIndex(unittest.TestCase):
    def test_library_index_builder(self):
        from motionlib import catalog

        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            assets = root / "assets" / BASE.name
            shutil.copytree(BASE, assets)
            idx = catalog.build_index(root)
            self.assertEqual(idx["schema"], "motionlib.library.index/1")
            self.assertEqual(len(idx["assets"]), 1)
            entry = idx["assets"][0]
            self.assertEqual(entry["id"], BASE.name)
            self.assertIn("quality_status", entry)
            self.assertIn("tags", entry)


if __name__ == "__main__":
    unittest.main()
