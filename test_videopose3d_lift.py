"""Unit tests for optional VideoPose3D lift (skipped if weights/torch missing)."""

from __future__ import annotations

import unittest

import numpy as np


class VideoPose3DLift(unittest.TestCase):
    def test_lift_shape_when_weights_present(self):
        from motionlib.videopose3d_lift import lift_coco17_videopose3d, videopose3d_path

        if videopose3d_path() is None:
            self.skipTest("VideoPose3D weights not downloaded")
        try:
            import torch  # noqa: F401
        except ImportError:
            self.skipTest("torch not installed")
        coco = np.zeros((16, 17, 2), dtype=float)
        # Rough standing pose in pixels
        coco[:, :, 0] = 270
        coco[:, :, 1] = np.linspace(100, 800, 17)
        out = lift_coco17_videopose3d(coco, 540, 960)
        self.assertIsNotNone(out)
        self.assertEqual(out.shape, (16, 20, 3))
        # Hip-relative: joint 0 near origin
        self.assertLess(float(np.linalg.norm(out[:, 0, :].mean(0))), 0.05)


if __name__ == "__main__":
    unittest.main()
