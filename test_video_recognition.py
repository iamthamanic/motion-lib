"""WP08 video recognition gate tests."""

from __future__ import annotations

import unittest

from motionlib.acceptance import PASS
from motionlib.video_recognition import PARTIAL, evaluate_video_recognition


class VideoRecognitionGate(unittest.TestCase):
    def test_partial_when_mono_over_target(self):
        r = evaluate_video_recognition()
        self.assertEqual(r["status"], PARTIAL)
        self.assertFalse(r["full_video_recognition_approval"])
        self.assertEqual(r["motion_library_ingest"], PASS)
        self.assertEqual(r["storypipe_binding"], PASS)
        mono = next(c for c in r["checks"] if c["metric"] == "real_mono_mpjpe_mm")
        self.assertEqual(mono["status"], "FAIL")

    def test_pass_when_all_targets_met(self):
        r = evaluate_video_recognition(
            {
                "synthetic_3d_mpjpe_mm": 6.0,
                "real_mono_mpjpe_mm": 49.0,
                "real_multicam_mpjpe_mm": 20.0,
            }
        )
        self.assertEqual(r["status"], PASS)
        self.assertTrue(r["full_video_recognition_approval"])


if __name__ == "__main__":
    unittest.main()