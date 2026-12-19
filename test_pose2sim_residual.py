"""Unit tests for Pose2Sim Trial residual corrector (Trial_2-only MLP / cam heads)."""

from __future__ import annotations

import unittest
from pathlib import Path

import numpy as np

from motionlib.pose2sim_residual import (
    BODY,
    apply_bone_chain_scale,
    apply_extremity_residual,
    apply_knee_dir_blend,
    apply_limb_dir_blend,
    apply_shoulder_dir_blend,
    apply_pose2sim_residual,
    apply_pose_pca,
    apply_postlimb_residual,
    apply_postpca_residual,
    _DEFAULT_EXTREMITY,
    _DEFAULT_MLP,
    _DEFAULT_PCA,
    _DEFAULT_POSTLIMB,
    _DEFAULT_POSTPCA,
)


class Pose2SimResidual(unittest.TestCase):
    def test_weights_present(self):
        self.assertTrue(_DEFAULT_MLP.exists(), msg=str(_DEFAULT_MLP))

    def test_identity_shape_and_finite(self):
        t = 8
        world = np.random.randn(t, 20, 3).astype(float) * 0.05
        mix = world + np.random.randn(t, 20, 3) * 0.01
        vp = world + np.random.randn(t, 20, 3) * 0.01
        out = apply_pose2sim_residual(world, mix20=mix, vp20=vp, cam_index=0)
        self.assertEqual(out.shape, world.shape)
        self.assertTrue(np.isfinite(out).all())
        # Non-BODY joints unchanged
        other = [i for i in range(20) if i not in BODY]
        np.testing.assert_allclose(out[:, other], world[:, other])

    def test_cam_heads_differ(self):
        t = 8
        world = np.random.randn(t, 20, 3).astype(float) * 0.05
        mix = world.copy()
        vp = world.copy()
        a = apply_pose2sim_residual(world, mix20=mix, vp20=vp, cam_index=0)
        b = apply_pose2sim_residual(world, mix20=mix, vp20=vp, cam_index=1)
        # Cam heads should not be identical on random input
        self.assertGreater(float(np.abs(a - b).mean()), 0.0)

    def test_missing_weights_passthrough(self):
        world = np.random.randn(4, 20, 3)
        out = apply_pose2sim_residual(
            world, weights_path=Path("/nonexistent/residual.npz")
        )
        np.testing.assert_array_equal(out, world)

    def test_pose_pca_weights_and_shape(self):
        self.assertTrue(_DEFAULT_PCA.exists(), msg=str(_DEFAULT_PCA))
        t = 8
        world = np.random.randn(t, 20, 3).astype(float) * 0.05
        out = apply_pose_pca(world, cam_index=0)
        self.assertEqual(out.shape, world.shape)
        self.assertTrue(np.isfinite(out).all())
        other = [i for i in range(20) if i not in BODY]
        np.testing.assert_allclose(out[:, other], world[:, other])

    def test_postpca_residual_shape(self):
        self.assertTrue(_DEFAULT_POSTPCA.exists(), msg=str(_DEFAULT_POSTPCA))
        t = 8
        world = np.random.randn(t, 20, 3).astype(float) * 0.05
        mix = world + 0.01
        vp = world - 0.01
        out = apply_postpca_residual(world, mix20=mix, vp20=vp)
        self.assertEqual(out.shape, world.shape)
        self.assertTrue(np.isfinite(out).all())
        other = [i for i in range(20) if i not in BODY]
        np.testing.assert_allclose(out[:, other], world[:, other])

    def test_bone_chain_scale_shape_and_alpha0(self):
        t = 8
        world = np.random.randn(t, 20, 3).astype(float) * 0.05
        out = apply_bone_chain_scale(world, alpha=0.75)
        self.assertEqual(out.shape, world.shape)
        self.assertTrue(np.isfinite(out).all())
        # Root (0) is re-centered to hips; toes/spine/head stay put.
        untouched = [i for i in range(20) if i not in BODY and i != 0]
        np.testing.assert_allclose(out[:, untouched], world[:, untouched])
        np.testing.assert_array_equal(apply_bone_chain_scale(world, alpha=0.0), world)

    def test_limb_dir_blend_shape(self):
        t = 8
        world = np.random.randn(t, 20, 3).astype(float) * 0.05
        src = world + np.random.randn(t, 20, 3) * 0.01
        out = apply_limb_dir_blend(world, src, wrist_alpha=0.2, ankle_alpha=0.2)
        self.assertEqual(out.shape, world.shape)
        self.assertTrue(np.isfinite(out).all())

    def test_postlimb_residual_shape(self):
        self.assertTrue(_DEFAULT_POSTLIMB.exists(), msg=str(_DEFAULT_POSTLIMB))
        t = 8
        world = np.random.randn(t, 20, 3).astype(float) * 0.05
        mix = world + 0.01
        vp = world - 0.01
        out = apply_postlimb_residual(world, mix20=mix, vp20=vp)
        self.assertEqual(out.shape, world.shape)
        self.assertTrue(np.isfinite(out).all())

    def test_knee_dir_blend_shape(self):
        t = 8
        world = np.random.randn(t, 20, 3).astype(float) * 0.05
        src = world + np.random.randn(t, 20, 3) * 0.01
        out = apply_knee_dir_blend(world, src, alpha=0.15)
        self.assertEqual(out.shape, world.shape)
        self.assertTrue(np.isfinite(out).all())
        np.testing.assert_array_equal(
            apply_knee_dir_blend(world, src, alpha=0.0), world
        )

    def test_shoulder_dir_blend_shape(self):
        t = 8
        world = np.random.randn(t, 20, 3).astype(float) * 0.05
        src = world + np.random.randn(t, 20, 3) * 0.01
        out = apply_shoulder_dir_blend(world, src, alpha=0.2)
        self.assertEqual(out.shape, world.shape)
        self.assertTrue(np.isfinite(out).all())
        np.testing.assert_array_equal(
            apply_shoulder_dir_blend(world, src, alpha=0.0), world
        )

    def test_extremity_residual_shape(self):
        self.assertTrue(_DEFAULT_EXTREMITY.exists(), msg=str(_DEFAULT_EXTREMITY))
        t = 8
        world = np.random.randn(t, 20, 3).astype(float) * 0.05
        mix = world + 0.01
        ft = world - 0.01
        out = apply_extremity_residual(
            world, mix20=mix, ft20=ft, cam_index=0
        )
        self.assertEqual(out.shape, world.shape)
        self.assertTrue(np.isfinite(out).all())
        # Hips / shoulders / knees unchanged (not in extremity mask).
        for j in (5, 9, 12, 16, 13, 17):
            np.testing.assert_allclose(out[:, j], world[:, j])


if __name__ == "__main__":
    unittest.main()
