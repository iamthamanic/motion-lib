"""Unit tests for free MotionBERT COCO↔H36M mapping helpers."""

from __future__ import annotations

import unittest

import numpy as np

from motionlib.motionbert_lift import (
    coco17_to_h36m17,
    ensemble_multi,
    ensemble_with_mediapipe,
    h36m17_to_motionlib20,
    refine_depth_sign_to_2d,
    refine_scale_to_2d,
    select_hypothesis,
)


class MotionBertMapping(unittest.TestCase):
    def test_coco_h36m_round_trip_body(self):
        coco = np.arange(17 * 2, dtype=float).reshape(17, 2)
        h36 = coco17_to_h36m17(coco[None])[0]
        self.assertEqual(h36.shape, (17, 2))
        # Mid-hip is mean of COCO 11/12
        np.testing.assert_allclose(h36[0], (coco[11] + coco[12]) / 2)

    def test_h36m_to_motionlib_hip_centred(self):
        h = np.random.randn(4, 17, 3)
        ml = h36m17_to_motionlib20(h)
        self.assertEqual(ml.shape, (4, 20, 3))
        np.testing.assert_allclose(ml[:, 0], 0, atol=1e-8)

    def test_ensemble_shapes(self):
        mp = np.random.randn(5, 20, 3)
        mb = np.random.randn(5, 20, 3)
        out = ensemble_with_mediapipe(mp, mb, alpha=0.5)
        self.assertEqual(out.shape, mp.shape)
        # alpha=0 returns MP hip-relative structure translated to MP hips
        out0 = ensemble_with_mediapipe(mp, mb, alpha=0.0)
        for i in range(5):
            np.testing.assert_allclose(
                out0[i] - out0[i, 0], mp[i] - mp[i, 0], atol=1e-6
            )

    def test_ensemble_multi_weights(self):
        mp = np.random.randn(3, 20, 3)
        a = np.random.randn(3, 20, 3)
        b = np.random.randn(3, 20, 3)
        out = ensemble_multi(mp, [a, b], weights=[1.0, 0.0, 0.0])
        for i in range(3):
            np.testing.assert_allclose(
                out[i] - out[i, 0], mp[i] - mp[i, 0], atol=1e-6
            )

    def test_soft_ensemble_by_2d_shape(self):
        from motionlib.motionbert_lift import soft_ensemble_by_2d

        F, J = 8, 20
        a = np.zeros((F, J, 3))
        b = np.ones((F, J, 3)) * 0.1
        coco = np.zeros((F, 17, 2))
        coco[:, :, 0] = 100
        coco[:, :, 1] = 200
        out = soft_ensemble_by_2d([a, b], coco, 640, 480, temperature=10.0)
        self.assertEqual(out.shape, (F, J, 3))
        self.assertTrue(np.isfinite(out).all())

    def test_select_hypothesis_picks_single(self):
        a = np.random.randn(4, 20, 3)
        coco = np.random.rand(4, 17, 2) * 100
        out = select_hypothesis([a], coco, 100.0, 100.0)
        np.testing.assert_allclose(out, a)

    def test_tt_refine_shapes(self):
        a = np.random.randn(3, 20, 3)
        coco = np.random.rand(3, 17, 2) * 200 + 50
        s = refine_scale_to_2d(a, coco, 640.0, 480.0, scales=(1.0,))
        d = refine_depth_sign_to_2d(a, coco, 640.0, 480.0)
        self.assertEqual(s.shape, a.shape)
        self.assertEqual(d.shape, a.shape)


if __name__ == "__main__":
    unittest.main()
