import io
import os
import shutil
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path

import numpy as np

from motionlib import community, core
from motionlib.golden import compare, sample
from motionlib.retarget import project
from motionlib.rig import fk, solve

BASE = Path("golden/00000000000a")


class Test(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = Path(tmp.name)
        prev = core.LIB
        self.addCleanup(setattr, core, "LIB", prev)
        self.addCleanup(setattr, community, "LIB", community.LIB)
        core.LIB = self.p / "library"
        community.LIB = self.p / "dest"
        self.item = core.LIB / BASE.name
        shutil.copytree(BASE, self.item)

    def test_all(self):
        for i in range(10):
            d = Path("golden") / f"{i + 1:012x}"
            core.validate(d)
            raw = (d / "motion.glb").read_bytes()
            self.assertEqual(struct.unpack("<4sII", raw[:12]), (b"glTF", 2, len(raw)))
            self.assertEqual(compare(d, d)["mpjpe_mm"], 0)

    def test_solve(self):
        for i in range(10):
            x = fk(*sample(i))
            np.testing.assert_allclose(fk(x[:, 0], solve(x)), x, atol=0.00001)

    def test_private(self):
        for k in ["source.mp4", "observations.json"]:
            (self.item / k).write_bytes(b"private")
            m = core.read(self.item / "manifest.json")
            m["files"][k] = core.digest(self.item / k)
            core.save(self.item / "manifest.json", m)
        path = self.p / (BASE.name + ".zip")
        core.pack(BASE.name, path, "CC-BY-4.0", "Test")
        with zipfile.ZipFile(path) as z:
            self.assertNotIn("source.mp4", z.namelist())
            self.assertNotIn("observations.json", z.namelist())
        self.assertEqual(community.index(self.p)[0]["credit"], "Test")
        self.assertEqual(community.install(path)["id"], BASE.name)
        with self.assertRaises(ValueError):
            community.install(path)

    def test_broken(self):
        (self.item / "motion.json").write_text("{}")
        with self.assertRaises(ValueError):
            core.validate(self.item)

    def test_id(self):
        for name in ["../", "/etc", "0123456789ab", ""]:
            with self.assertRaises(ValueError):
                core.get(name)

    def test_search(self):
        self.assertEqual(len(list(core.search("WINK demo"))), 1)

    def test_clip(self):
        from motionlib.retarget import clip

        c = clip(self.item, core.read(Path("wave-map.json")), "hero", "L01")
        keys = c["clips"][c["events"][0]["value"]]["keys"]
        self.assertEqual(sum(k["frames"] for k in keys), 48)
        self.assertEqual(len(set(k["pose"] for k in keys)), 3)

    def test_story(self):
        e = core.story(BASE.name, "hero", "L01", "wave")
        self.assertEqual(e["events"][0]["action"], e["actions"][0]["id"])
        with self.assertRaises(ValueError):
            core.story(BASE.name, "hero", "L01", "wave", "unknown")

    def test_license(self):
        with self.assertRaises(ValueError):
            core.pack(BASE.name, io.BytesIO(), "CC0-1.0", "")

    def test_retarget(self):
        pts = project(BASE, core.read(Path("small-rig.json")))["positions"]
        np.testing.assert_allclose(pts, fk(*sample(9)) * 0.8, atol=1e-5)

    @unittest.skipUnless(os.getenv("ML_VIDEO"), "Model cache or download needed")
    def test_video(self):
        for planar in [False, True]:
            m = core.ingest(Path("golden/wave-input.mp4"), {"planar": planar})
            errors = compare(BASE, core.get(m["id"]))
            print("planar", planar, errors)
            self.assertGreater(m["quality"]["coverage"], 0.9)
            self.assertLess(errors["mpjpe_mm"], 40 if planar else 50)

    @unittest.skipUnless(os.getenv("ML_BLENDER"), "Blender needed")
    def test_blender_30fps(self):
        root, q = sample(9)
        src = self.p / "rate.glb"
        core.glb(src, root, q, 30)
        out = self.p / "rate.json"
        core.blender(src, out)
        self.assertAlmostEqual(core.read(out)["fps"], 30, places=3)
        np.testing.assert_allclose(core.read(out)["points"], fk(root, q), atol=0.00001)

    @unittest.skipUnless(os.getenv("ML_BLENDER"), "Blender needed")
    def test_blender(self):
        core.blender(BASE / "motion.glb", self.p / "out.fbx")
        for f in [BASE / "motion.glb", BASE / "motion.bvh", self.p / "out.fbx"]:
            out = self.p / (f.suffix + ".json")
            core.blender(f, out)
            np.testing.assert_allclose(
                core.read(out)["points"], fk(*sample(9)), atol=0.00001
            )


if __name__ == "__main__":
    unittest.main()
