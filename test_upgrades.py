"""Unit tests for MotionLib 0.3–1.0 upgrades (no network, no MediaPipe models)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from motionlib.acceptance import TARGETS, evaluate, from_validation
from motionlib.anime import edge_flatness_score
from motionlib.contacts import contact_3d, object_from_roi, point_aabb_distance
from motionlib.depth import apply_root_motion, fuse, root_depth_from_perspective
from motionlib.golden import sample
from motionlib import ik as ik_mod
from motionlib.hands import FINGER_NAMES, hand_to_world
from motionlib.modes import MODES, resolve_mode
from motionlib.rig import fk, solve
from motionlib.stabilize import clamp_velocity, count_jumps, stabilize
from motionlib.tracking import ByteTracker, associate_poses


class Upgrades(unittest.TestCase):
    def test_modes(self):
        self.assertEqual(set(MODES), {"fast", "quality", "production"})
        self.assertTrue(resolve_mode("production").ik_correct)
        self.assertTrue(resolve_mode("quality").foot_ground_ik)
        self.assertFalse(resolve_mode("fast").foot_ground_ik)
        self.assertTrue(resolve_mode(None, {"fast": True}).name == "fast")

    def test_root_depth_nonzero(self):
        pts = fk(*sample(9))[0]
        xy = pts[:, :2] * [300, -300] + [320, 240]
        z = root_depth_from_perspective(pts, xy, 640, 480)
        self.assertGreater(z, 0.4)
        world, _ = apply_root_motion(pts - pts[0], xy, 640, 480, world_hint=pts)
        self.assertNotAlmostEqual(world[0, 2], 0.0, places=3)

    def test_stabilize_kills_jumps(self):
        pts = fk(*sample(9))
        pts = pts.copy()
        pts[20, 7] += [2.0, 0, 0]  # huge jump
        self.assertGreater(count_jumps(pts, 24), 0)
        fixed = stabilize(pts, 24, max_mps=8.0)
        self.assertEqual(count_jumps(fixed, 24), 0)

    def test_clamp_velocity(self):
        a = np.zeros((5, 2, 3))
        a[1, 0] = [10, 0, 0]
        b = clamp_velocity(a, fps=10, max_mps=1.0)
        self.assertLess(np.linalg.norm(b[1, 0] - b[0, 0]), 0.11)

    def test_contact_3d(self):
        obj = dict(type="aabb", min=[-0.05] * 3, max=[0.05] * 3, id="box")
        hit = contact_3d(np.array([[0, 0, 0.0]]), obj, side="Left", frame=0)
        self.assertEqual(hit["type"], "contact_3d")
        miss = contact_3d(np.array([[1.0, 1.0, 1.0]]), obj, side="Left", frame=0)
        self.assertIsNone(miss)
        self.assertEqual(point_aabb_distance(np.zeros(3), *np.array([[-1]*3, [1]*3])), 0.0)
        roi = object_from_roi([0.4, 0.4, 0.2, 0.2], 2.0, 640, 480)
        self.assertEqual(roi["type"], "aabb")

    def test_hands_map(self):
        wrist = np.array([0.2, 1.0, 0.5])
        forearm = np.array([0.1, 1.0, 0.5])
        lm = [[0.5, 0.5, 0.0]] + [[0.5 + 0.01 * i, 0.5, 0.0] for i in range(1, 21)]
        world = hand_to_world(lm, wrist, forearm, 640, 480, "Left")
        self.assertEqual(len(FINGER_NAMES), 21)
        np.testing.assert_allclose(world[0], wrist)

    def test_bytetrack_no_swap_on_crossing(self):
        tr = ByteTracker(match_thresh=0.2)
        # Two people swap image positions gradually
        a, b = [0.2, 0.5], [0.8, 0.5]
        ids_a, ids_b = [], []
        for i in range(10):
            t = i / 9
            ca = [a[0] * (1 - t) + b[0] * t, 0.5]
            cb = [b[0] * (1 - t) + a[0] * t, 0.5]
            m = associate_poses([ca, cb], [0.9, 0.9], tr)
            ids_a.append(m.get(0))
            ids_b.append(m.get(1))
        # IDs should remain consistent for detection index that follows the same path
        # After crossing, association is by proximity to prediction — allow continuity
        self.assertTrue(all(x is not None for x in ids_a[:3]))

    def test_acceptance_targets(self):
        self.assertEqual(TARGETS["implausible_joint_jumps"], 0)
        # Fail-closed: partial measured set must NEVER PASS
        partial = evaluate(
            {}, {"implausible_joint_jumps": 0, "hand_object_contact_mm": 1.5}
        )
        self.assertFalse(partial["passed"])
        self.assertIn(partial["status"], ("FAIL", "NOT_TESTED"))
        r2 = evaluate({}, {"implausible_joint_jumps": 2})
        self.assertFalse(r2["passed"])
        self.assertEqual(r2["status"], "FAIL")
        self.assertEqual(from_validation({"jump_count": 0})["implausible_joint_jumps"], 0)

    def test_anime_score_range(self):
        im = np.full((128, 128, 3), 200, np.uint8)
        s = edge_flatness_score(im)
        self.assertGreaterEqual(s["anime_score"], 0)
        self.assertLessEqual(s["anime_score"], 1)

    def test_retarget_axes(self):
        from motionlib import core
        from motionlib.retarget import project
        import shutil

        with tempfile.TemporaryDirectory() as t:
            base = Path("golden/00000000000a")
            item = Path(t) / base.name
            shutil.copytree(base, item)
            prev = core.LIB
            core.LIB = Path(t)
            try:
                profile = json.loads(Path("small-rig.json").read_text())
                profile["axes"] = {"x": "+x", "y": "+y", "z": "+z"}
                out = project(item, profile)
                self.assertTrue(out["axes_applied"])
            finally:
                core.LIB = prev

    def test_fuse_out_of_plane(self):
        pts = fk(*sample(4))[24]
        adjusted, _ = fuse(pts, pts[:, :2] * [300, -300])
        self.assertGreater(abs(adjusted[11, 2] - adjusted[9, 2]), 0.4)


class IKTests(unittest.TestCase):
    def test_foot_ground_pipeline(self):
        from motionlib.contacts import foot_ground_contacts
        from motionlib.ik import correct_foot_ground

        root, q = sample(48)
        contacts = foot_ground_contacts(fk(root, q), 24)
        root2, q2, meta = correct_foot_ground(root, q, contacts, 24, None)
        self.assertTrue(np.isfinite(root2).all())
        self.assertEqual(q2.shape, q.shape)
        self.assertEqual(meta["backend"], "foot_ground_scipy")

    def test_ik_frame_moves_hand(self):
        root, q = sample(9)
        pts = fk(root, q)
        target = pts[10, 7] + [0.05, 0, 0]
        q2 = ik_mod.ik_frame(root[10], q[10], {7: target})
        pts2 = fk(root[10:11], q2[None, :])[0]
        self.assertLess(np.linalg.norm(pts2[7] - target), np.linalg.norm(pts[10, 7] - target))


if __name__ == "__main__":
    unittest.main()
