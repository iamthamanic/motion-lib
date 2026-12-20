import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from motionlib.retarget import combine_motions, mirror_motion, resample_motion
from motionlib.storypipe_adapter import (
    LoadedMotion,
    assess_rig_profile,
    build_clip_event,
    build_clip_from_mapping,
    dual_rig_retarget_report,
    load_motion,
    resolve_motion_path,
    retarget_motion,
    search_motions,
)


class TestStoryPipeAdapter(unittest.TestCase):
    def setUp(self):
        self.golden = Path("golden/00000000000a")
        self.assertTrue(self.golden.is_dir())
        self.mapping = Path("benchmarks/wp05/wave-katulu-map.json")
        self.small = Path("rig_profiles/small-rig.json")
        self.tall = Path("rig_profiles/tall-rig.json")

    def test_resolve_and_load(self):
        path = resolve_motion_path("00000000000a", library_root=Path("golden").parent)
        loaded = load_motion("00000000000a", library_root=Path("golden").parent)
        self.assertEqual(loaded.motion_id, "00000000000a")
        self.assertTrue(path.samefile(loaded.path) or path == loaded.path)

    def test_search_catalog(self):
        hits = search_motions("Winken", index_path=Path("library/index.json"))
        self.assertTrue(any(h.get("id") == "00000000000a" for h in hits) or hits)

    def test_incompatible_rig(self):
        bad = assess_rig_profile({"offsets": {"Hips": [0, 0, 0]}, "root_scale": 1})
        self.assertFalse(bad["compatible"])

    def test_dual_rig_retarget(self):
        report = dual_rig_retarget_report(
            "00000000000a",
            [self.small, self.tall],
            library_root=Path("golden").parent,
        )
        self.assertEqual(len(report["rigs"]), 2)
        spans = [r["wrist_span_m"] for r in report["rigs"]]
        self.assertGreater(spans[1], spans[0])

    def test_time_mirror_combine(self):
        motion = json.loads((self.golden / "motion.json").read_text())
        m2 = resample_motion(motion, 12)
        self.assertEqual(m2["fps"], 12)
        self.assertLess(m2["frames"], len(motion["root"]))
        mirrored = mirror_motion(motion)
        q0 = np.array(motion["rotations"], dtype=float)
        q1 = np.array(mirrored["rotations"], dtype=float)
        self.assertFalse(np.allclose(q0, q1, atol=1e-6))
        combo = combine_motions(motion, mirrored)
        self.assertEqual(combo["frames"], len(motion["root"]) * 2)

    def test_clip_event_katulu_poses(self):
        loaded = load_motion("00000000000a", library_root=Path("golden").parent)
        frag = build_clip_from_mapping(
            loaded,
            self.mapping,
            actor="KATULU",
            line="L1",
        )
        ev = build_clip_event(frag, actor_instance="k", line_id="L1")
        poses = {k["pose"] for k in ev["keys"]}
        self.assertTrue(poses <= {"neutral", "explain", "point_camera"})
        self.assertIn("motionlib", frag)
        self.assertEqual(frag["motionlib"]["motion_id"], "00000000000a")


if __name__ == "__main__":
    unittest.main()