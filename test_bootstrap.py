"""Tests for motion library bootstrap: importers, license gate, dedup, pipeline."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
BVH = ROOT / "golden" / "bootstrap" / "minimal.bvh"


class TestBoneMap(unittest.TestCase):
    def test_mixamo_style_names(self):
        from motionlib.importers.bone_map import map_bone_name, coverage

        self.assertEqual(map_bone_name("mixamorig:Hips"), "Hips")
        self.assertEqual(map_bone_name("LeftUpLeg"), "LeftUpLeg")
        self.assertEqual(map_bone_name("lShin"), "LeftLeg")
        cov = coverage(
            [
                "Hips",
                "Spine",
                "Neck",
                "Head",
                "LeftArm",
                "RightArm",
                "LeftUpLeg",
                "RightUpLeg",
                "LeftLeg",
                "RightLeg",
                "LeftFoot",
                "RightFoot",
            ]
        )
        self.assertGreaterEqual(cov["coverage"], 0.5)


class TestBvhNative(unittest.TestCase):
    def test_minimal_bvh(self):
        from motionlib.importers import extract_file, read_bvh

        self.assertTrue(BVH.is_file(), "fixture missing")
        report = read_bvh(BVH)
        self.assertTrue(report.ok, report.errors)
        self.assertEqual(len(report.clips), 1)
        clip = report.clips[0]
        self.assertGreaterEqual(len(clip.points), 2)
        self.assertEqual(clip.points.shape[1], 20)
        # extract_file path
        report2 = extract_file(BVH)
        self.assertTrue(report2.ok)


class TestLicenseGate(unittest.TestCase):
    def test_public_and_quarantine(self):
        from motionlib.license_gate import build_provenance, gate_for_publish

        pub = build_provenance(
            source="cmu", original_id="01_01", license="CMU-MOCAP", checksum="abc"
        )
        g = gate_for_publish(pub)
        self.assertTrue(g["allow_public"])

        mix = build_provenance(
            source="mixamo", original_id="wave", license="Mixamo-Restricted"
        )
        g2 = gate_for_publish(mix)
        self.assertFalse(g2["allow_public"])
        self.assertTrue(g2["allow_private"])

        unk = build_provenance(source="x", original_id="y", license="mystery-lic")
        g3 = gate_for_publish(unk)
        self.assertEqual(g3["status"], "quarantine")


class TestDedup(unittest.TestCase):
    def test_signature_stable(self):
        from motionlib.dedup import motion_signature, classify_relation

        root = np.zeros((24, 3))
        root[:, 2] = np.linspace(0, 1, 24)
        rot = np.zeros((24, 20, 4))
        rot[..., 3] = 1.0
        motion = {"root": root.tolist(), "rotations": rot.tolist()}
        a = motion_signature(motion)
        b = motion_signature(motion)
        self.assertEqual(a, b)
        rel = classify_relation(
            file_sha_a="aa",
            file_sha_b="aa",
            sig_a=a,
            sig_b=b,
            frames_a=24,
            fps_a=24,
            frames_b=24,
            fps_b=24,
        )
        self.assertEqual(rel["kind"], "identical_file")


class TestOllamaSchema(unittest.TestCase):
    def test_validate_drops_numeric(self):
        from motionlib.ollama_cloud import validate_semantic

        obj = validate_semantic(
            {
                "description": "A walk cycle",
                "tags": ["walk", "loop"],
                "action_class": "locomotion",
                "phases": ["stance", "swing"],
                "root": [[0, 0, 0]],
                "fps": 99,
            }
        )
        self.assertNotIn("root", obj)
        self.assertIn("root", obj["_dropped_numeric_fields"])
        self.assertEqual(obj["action_class"], "locomotion")


class TestPipelineIngest(unittest.TestCase):
    def test_ingest_bvh_to_asset(self):
        from motionlib.license_gate import build_provenance
        from motionlib.pipeline import process_source_file
        from motionlib.importers import read_bvh

        report = read_bvh(BVH)
        self.assertTrue(report.ok)
        with tempfile.TemporaryDirectory() as tmp:
            lib = Path(tmp) / "library"
            lib.mkdir()
            prov = build_provenance(
                source="test",
                original_id="minimal",
                license="CC0-1.0",
                checksum="test",
                format="bvh",
            )
            out = process_source_file(
                BVH,
                provenance=prov,
                dest_lib=lib,
                library_index_root=lib,
                semantic=False,
                skip_duplicates=False,
                features={"allow_quarantine_process": True},
            )
            self.assertGreaterEqual(out["clips_identified"], 1)
            self.assertTrue(out["processed"] or out["tech_failed"])
            if out["tech_failed"]:
                # Surface for debugging but allow blender-less environments
                # Native BVH path should succeed without Blender
                self.fail(out["tech_failed"])
            asset_id = out["processed"][0]["id"]
            man = json.loads((lib / asset_id / "manifest.json").read_text())
            self.assertEqual(man["license"], "CC0-1.0")
            self.assertIn("provenance", man)


class TestSourcesRegistry(unittest.TestCase):
    def test_all_seven(self):
        from motionlib.sources import list_sources

        names = set(list_sources())
        for s in ("cmu", "100style", "quaternius", "accad", "kinemiq", "meshy", "mixamo"):
            self.assertIn(s, names)


class TestLibrarySearch(unittest.TestCase):
    def test_winken_matches_wave_title(self):
        from motionlib.library_search import rank_rows

        rows = [
            {
                "id": "a",
                "title": "wave-input",
                "display_title": "wave-input",
                "tags": ["humanoid", "Hand oben links"],
            },
            {
                "id": "b",
                "title": "run-fast",
                "display_title": "run-fast",
                "tags": ["humanoid", "Beinarbeit"],
            },
        ]
        hits = rank_rows(rows, "winken", "all")
        self.assertTrue(hits)
        self.assertEqual(hits[0]["id"], "a")

    def test_catalog_list_prefers_index(self):
        from motionlib.library_paths import catalog_index_path
        from motionlib.studio_items import list_items

        if not catalog_index_path().is_file():
            self.skipTest("no library/index.json")
        items = list_items()
        self.assertGreater(len(items), 0)
        origins = {i.get("library_origin") for i in items}
        self.assertIn("catalog", origins)


class TestStudioItems(unittest.TestCase):
    def test_library_tags_taxonomy(self):
        from motionlib.studio_items import library_tags_for_row

        row = {
            "tags": ["humanoid", "Beinarbeit"],
            "body_regions": ["Beine"],
            "action_class": "walking",
            "source_kind": "cmu",
            "quality_status": "approved",
            "semantic": {"locomotion": "forward", "tags": ["outdoor"]},
        }
        tags = library_tags_for_row(row)
        labels = {t["label"] for t in tags}
        kinds = {t["kind"] for t in tags}
        self.assertIn("Beinarbeit", labels)
        self.assertIn("walking", labels)
        self.assertIn("cmu", labels)
        self.assertIn("locomotion", kinds)

    def test_cryptic_title_enrichment(self):
        from motionlib.studio_items import display_title, duplicate_key, is_cryptic_title

        self.assertTrue(is_cryptic_title("cam01"))
        m = {
            "title": "cam01",
            "tags": ["humanoid", "Beinarbeit"],
            "frames": 90,
            "fps": 30,
            "source": {"kind": "video"},
        }
        disp = display_title(m)
        self.assertTrue(disp.lower().startswith("person "))
        self.assertIn("bein", disp.lower())
        k1 = duplicate_key(m, display=display_title(m))
        m2 = {**m, "id": "bbbbbbbbbbbb"}
        self.assertEqual(k1, duplicate_key(m2, display=display_title(m2)))

    def test_dedupe_collapses_source_sha_and_oid(self):
        from motionlib.studio_items import dedupe_rows

        base = {
            "id": "aaaaaaaaaaaa",
            "title": "cam01",
            "tags": ["humanoid", "Beinarbeit"],
            "frames": 90,
            "fps": 30,
            "source_kind": "bvh",
            "display_title": "Person geht.",
            "library_origin": "catalog",
            "imported_at": "2026-01-01T00:00:00+00:00",
        }
        clone_oid = {
            **base,
            "id": "bbbbbbbbbbbb",
            "source_original_id": "cmu:01_01::01_01",
            "source_sha256": "aa" * 32,
            "motion_sig": "sig111",
        }
        clone_sha = {
            **base,
            "id": "cccccccccccc",
            "source_original_id": "cmu:01_01::01_01::part2",
            "source_sha256": "aa" * 32,
            "motion_sig": "sig222",
        }
        other = {
            **base,
            "id": "dddddddddddd",
            "source_original_id": "cmu:02_02::02_02",
            "source_sha256": "bb" * 32,
            "motion_sig": "sig333",
        }
        out, collapsed = dedupe_rows([clone_oid, clone_sha, other])
        ids = {r["id"] for r in out}
        self.assertEqual(collapsed, 1)
        self.assertIn(clone_oid["id"], ids)
        self.assertNotIn(clone_sha["id"], ids)
        self.assertIn(other["id"], ids)


class TestBatchDryRun(unittest.TestCase):
    def test_empty_cache_reports_blocked(self):
        from motionlib.batch_ingest import run_source

        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "cache"
            out = run_source(
                "quaternius",
                cache_dir=cache,
                dry_run=True,
                max_files=1,
                connector_kwargs={"auto_download": False},
            )
            self.assertEqual(out["available"], 0)
            self.assertTrue(out.get("blocked_reason"))


if __name__ == "__main__":
    unittest.main()
