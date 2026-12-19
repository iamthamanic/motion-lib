"""WP13: GitHub publish fetch + StoryPipe retrieve (offline mirror tests)."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from motionlib.github_catalog import (
    GitHubCatalogClient,
    GitHubCatalogError,
    publishable_file_names,
)
from motionlib.import_finalize import assess_asset, finalize_import_batch
from motionlib.license_gate import build_provenance
from motionlib.pipeline import process_source_file
from motionlib.storypipe_adapter import (
    StoryPipeAdapterError,
    retrieve_published_motion,
    auto_mapping_from_motion,
)

BVH = Path(__file__).resolve().parent / "golden" / "bootstrap" / "minimal.bvh"
REPO_ROOT = Path(__file__).resolve().parent
STARTER_ID = "00000000000a"


class TestWP13GitHub(unittest.TestCase):
    def test_publishable_files_block_source(self):
        man = {"files": {"motion.json": "a", "source.mp4": "b", "validation.json": "c"}}
        names = publishable_file_names(man)
        self.assertIn("motion.json", names)
        self.assertNotIn("source.mp4", names)

    def test_fetch_starter_from_local_mirror(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "fetched"
            loaded = retrieve_published_motion(
                STARTER_ID,
                cache_library=cache,
                local_mirror_root=REPO_ROOT,
                library_root=Path(tmp) / "empty",
            )
            self.assertEqual(loaded.motion_id, STARTER_ID)
            self.assertTrue((cache / "assets" / STARTER_ID / "motion.json").is_file())

    def test_fetch_idempotent_skip(self):
        client = GitHubCatalogClient(local_root=REPO_ROOT)
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "assets"
            first = client.fetch_asset(STARTER_ID, dest)
            self.assertFalse(first["idempotent"])
            second = client.fetch_asset(STARTER_ID, dest)
            self.assertTrue(second["idempotent"])

    def test_checksum_mismatch_raises(self):
        client = GitHubCatalogClient(local_root=REPO_ROOT)

        def bad_fetch(path: str) -> bytes:
            data = _local_read(REPO_ROOT, path)
            if path.endswith("/motion.json"):
                return data + b" "
            return data

        client._fetch_bytes = bad_fetch
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(GitHubCatalogError) as ctx:
                client.fetch_asset(STARTER_ID, Path(tmp) / "assets", skip_existing=False)
            self.assertEqual(ctx.exception.code, "CHECKSUM_MISMATCH")

    def test_import_finalize_publish_then_storypipe_clip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "library"
            staging = root / "_import_staging" / "assets"
            staging.mkdir(parents=True)
            prov = build_provenance(
                source="test",
                original_id="minimal",
                license="CMU-MOCAP",
                checksum="abc",
                format="bvh",
            )
            out = process_source_file(
                BVH,
                provenance=prov,
                dest_lib=staging,
                library_index_root=root,
                semantic=False,
                skip_duplicates=False,
                features={"allow_quarantine_process": True},
            )
            aid = out["processed"][0]["id"]
            self.assertEqual(assess_asset(staging / aid)["decision"], "publish")
            fin = finalize_import_batch(
                root,
                import_report={"sources": {"test": {"items": [{"status": "ok", "result": out}]}}},
            )
            self.assertEqual(fin["counts"]["published"], 1)
            published = root / "assets" / aid
            self.assertFalse(any(published.glob("source.*")))
            mirror = Path(tmp) / "mirror"
            shutil.copytree(root, mirror / "library")
            cache = Path(tmp) / "cache"
            loaded = retrieve_published_motion(
                aid,
                cache_library=cache,
                local_mirror_root=mirror,
                library_root=Path(tmp) / "nowhere",
            )
            mapping = auto_mapping_from_motion(loaded, ["neutral", "emphasis"])
            self.assertEqual(mapping["poses"]["neutral"]["id"], aid)


def _local_read(root: Path, path: str) -> bytes:
    return (root / path.lstrip("/")).read_bytes()


if __name__ == "__main__":
    unittest.main()