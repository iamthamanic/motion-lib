import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from motionlib import semantic
from motionlib.depth import fuse
from motionlib.golden import sample
from motionlib.multiview import triangulate
from motionlib.people import choose_tracks
from motionlib.quality import audit, image_contacts
from motionlib.rig import fk


class Precision(unittest.TestCase):
    def test_triangulation(self):
        truth = np.array(
            [[[0, 0.2, 3.0], [0.5, 0.4, 2.0]], [[0.3, 0.3, 2.0], [0.4, 0.1, 3.0]]]
        )
        cal = []
        xy = []
        for x in [-1, 0, 1]:
            p = np.column_stack([np.eye(3), [-x, 0, 0]])
            cal.append((np.diag([800.0, 800.0, 1.0]), np.zeros(4), np.eye(3), p))
            xy.append((truth[..., :2] - [x, 0]) * 800 / truth[..., 2:])
        a, ok, err = triangulate(cal, np.array(xy), np.ones((3, 2, 2)))
        self.assertTrue(ok.all())
        np.testing.assert_allclose(a, truth, atol=1e-8)
        self.assertLess(err.max(), 1e-6)

    def test_underdetermined(self):
        with self.assertRaises(ValueError):
            triangulate([], [], [])

    def test_out_of_plane(self):
        pts = fk(*sample(4))[24]
        adjusted, _ = fuse(pts, pts[:, :2] * [300, -300])
        self.assertGreater(abs(adjusted[11, 2] - adjusted[9, 2]), 0.4)

    def test_tracking(self):
        tracks = [[(0, np.array([0.1, 0.2]))], [(0, np.array([0.8, 0.2]))]]
        self.assertEqual(
            choose_tracks(tracks, [[0.8, 0.19], [0.11, 0.2]], 1), {0: 1, 1: 0}
        )
        self.assertEqual(choose_tracks(tracks, [[0.8, 0.19]], 8), {})

    def test_review(self):
        pts = fk(*sample(9))
        pts[10, 7, 0] += 1
        report = audit(pts, 24, [{}, dict(cut=True)])
        self.assertEqual(report["cut_frames"], [1])
        self.assertIn(10, report["jump_frames"])

    def test_projected_contact(self):
        out = image_contacts(
            [
                dict(
                    object=[0, 0, 0.2, 0.3],
                    hands=[dict(side="left", xyz=[[0.1, 0.1, 0]] * 4)],
                )
            ]
        )
        self.assertEqual(out[0]["type"], "image_overlap_only")

    def test_semantic_protocol(self):
        for cloud in [True, False]:
            with (
                tempfile.TemporaryDirectory() as t,
                patch.dict(
                    "os.environ",
                    {
                        "OPENROUTER_API_KEY": "unit-test",
                        "MOTIONLIB_CLOUD_MODEL": "mock",
                    },
                    clear=False,
                ),
                patch("urllib.request.urlopen") as url,
            ):
                path = Path(t) / "fixture"
                shutil.copytree("golden/00000000000a", path)
                url.return_value = io.BytesIO(
                    json.dumps(
                        dict(choices=[dict(message=dict(content="testtag, testtag"))])
                    ).encode()
                )
                m = semantic.tag(path, cloud)
                req = url.call_args.args[0]
                self.assertEqual(len(json.loads(req.data)["messages"][0]["content"]), 7)
                self.assertEqual(req.has_header("Authorization"), cloud)
                self.assertEqual(m["tags"].count("testtag"), 1)
                self.assertEqual(m["tag_backend"], "openrouter" if cloud else "ollama")

    def test_semantic_auto_cloud_when_key_set(self):
        with (
            tempfile.TemporaryDirectory() as t,
            patch.dict(
                "os.environ",
                {
                    "OPENROUTER_API_KEY": "unit-test",
                    "MOTIONLIB_CLOUD_MODEL": "mock/cloud",
                    "MOTIONLIB_TAG_BACKEND": "auto",
                    "MOTIONLIB_OPENROUTER_BASE_URL": "https://example.test/v1",
                },
                clear=False,
            ),
            patch("urllib.request.urlopen") as url,
        ):
            path = Path(t) / "fixture"
            shutil.copytree("golden/00000000000a", path)
            url.return_value = io.BytesIO(
                json.dumps(
                    dict(choices=[dict(message=dict(content="winken, drehen"))])
                ).encode()
            )
            m = semantic.tag(path, None)
            req = url.call_args.args[0]
            self.assertTrue(req.full_url.startswith("https://example.test/v1/"))
            self.assertTrue(req.has_header("Authorization"))
            self.assertEqual(json.loads(req.data)["model"], "mock/cloud")
            self.assertEqual(m["tag_backend"], "openrouter")
            self.assertIn("winken", m["tags"])

    def test_semantic_cloud_requires_key(self):
        with (
            tempfile.TemporaryDirectory() as t,
            patch.dict("os.environ", {"OPENROUTER_API_KEY": ""}, clear=False),
        ):
            path = Path(t) / "fixture"
            shutil.copytree("golden/00000000000a", path)
            with self.assertRaises(ValueError):
                semantic.tag(path, True)

    def test_use_cloud_resolution(self):
        with patch.dict("os.environ", {"OPENROUTER_API_KEY": "x", "MOTIONLIB_TAG_BACKEND": "auto"}):
            self.assertTrue(semantic.use_cloud(None))
            self.assertFalse(semantic.use_cloud(False))
        with patch.dict(
            "os.environ",
            {"OPENROUTER_API_KEY": "x", "MOTIONLIB_TAG_BACKEND": "local"},
            clear=False,
        ):
            self.assertFalse(semantic.use_cloud(None))
        with patch.dict("os.environ", {"MOTIONLIB_TAG_BACKEND": "cloud"}, clear=False):
            self.assertTrue(semantic.use_cloud(None))
