"""BVH import normalization (reference strip, ground, calibrated offsets)."""

from __future__ import annotations

import unittest
from pathlib import Path

import numpy as np

from motionlib.importers.bvh_native import read_bvh, points_to_motion
from motionlib.importers.normalize import strip_leading_reference_pose
from motionlib.pipeline import _fit_timeline
from motionlib.quality import audit


class ImportNormalizeTests(unittest.TestCase):
    def test_cmu_segment_no_fk_jumps_after_pipeline(self):
        bvh = Path("/tmp/cmu13_01.bvh")
        if not bvh.is_file():
            self.skipTest("download /tmp/cmu13_01.bvh first")
        clip = read_bvh(bvh).clips[0]
        seg_pts, seg_fps, _, _ = _fit_timeline(clip.points, clip.fps)[0][0]
        root, q, offsets, _meta = points_to_motion(seg_pts, seg_fps, return_meta=True)
        from motionlib.rig import fk

        pts = fk(root, q, offsets)
        jumps = audit(pts, seg_fps, None)["jump_frames"]
        self.assertEqual(jumps, [])
        self.assertEqual(len(audit(pts, seg_fps, None)["below_floor"]), 0)

    def test_strip_detects_spike(self):
        pts = np.zeros((5, 3, 3))
        pts[1, 0, 0] = 5.0
        out, meta = strip_leading_reference_pose(pts, 30.0)
        self.assertEqual(meta["reference_frames_stripped"], 1)
        self.assertEqual(len(out), 4)


if __name__ == "__main__":
    unittest.main()