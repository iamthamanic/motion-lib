import json
import unittest
from pathlib import Path

from motionlib.storypipe_adapter import (
    WP12_MOTION_TYPES,
    StoryPipeAdapterError,
    agent_shot_pipeline,
    auto_mapping_from_motion,
    build_transition_motion,
    discover_rig_profiles,
    load_motion,
    pick_compatible_rig_profile,
    retarget_motion,
    select_motion_for_role,
)
from motionlib.starter_catalog import load_starter_entry, run_entry_regression


class TestWP12StoryPipe(unittest.TestCase):
    def setUp(self):
        self.library = Path("library")
        self.assertTrue((self.library / "starter-catalog.json").is_file())
        self.rigs = [
            Path("rig_profiles/small-rig.json"),
            Path("rig_profiles/tall-rig.json"),
        ]

    def test_wp12_motion_types_covered(self):
        self.assertEqual(len(WP12_MOTION_TYPES), 8)

    def test_agent_select_each_role(self):
        for role in WP12_MOTION_TYPES:
            if role == "motion_transitions":
                continue
            sel = select_motion_for_role(role, library_root=self.library)
            self.assertRegex(sel["motion_id"], r"^[a-f0-9]{12}$")
            load_motion(sel["motion_id"], library_root=self.library)

    def test_incompatible_rig_blocks_retarget(self):
        bad = json.loads(Path("rig_profiles/incompatible-partial.json").read_text())
        loaded = load_motion("00000000000a", library_root=Path("golden").parent)
        with self.assertRaises(StoryPipeAdapterError) as ctx:
            retarget_motion(loaded, bad)
        self.assertEqual(ctx.exception.code, "INCOMPATIBLE_RIG")

    def test_discover_rig_profiles_marks_partial_incompatible(self):
        rows = discover_rig_profiles()
        partial = next(r for r in rows if r["name"] == "incompatible-partial")
        self.assertFalse(partial["compatible"])
        self.assertTrue(partial["missing_joints"])

    def test_agent_shot_pipeline_walk_has_hip_motion(self):
        row = agent_shot_pipeline(
            "walk",
            actor="KATULU",
            line_id="L1",
            actor_instance="k",
            library_root=self.library,
        )
        kin = row["kinematics"]
        locomotion = (kin.get("hip_y_range_m") or 0) + (kin.get("hip_displacement_m") or 0)
        self.assertGreater(locomotion + (kin.get("wrist_span_mean_m") or 0), 0.05)
        self.assertGreaterEqual(len(row["clip_event"]["keys"]), 1)

    def test_motion_transition_combine(self):
        loaded, meta = build_transition_motion("sit", "stand_up", library_root=self.library)
        self.assertGreater(loaded.frames, 24)
        self.assertEqual(len(meta["segments"]), 2)

    def test_starter_regression_path(self):
        entry = load_starter_entry("walk", library_root=self.library)
        rep = run_entry_regression(entry, library_root=self.library, rig_profiles=self.rigs)
        self.assertTrue(rep.get("package_valid"))
        self.assertIn("retargeting", rep.get("checks") or {})

    def test_pick_compatible_rig(self):
        prof, path = pick_compatible_rig_profile(self.rigs, prefer="tall-rig")
        self.assertEqual(prof["name"], "tall-rig")
        self.assertTrue(path.is_file())

    def test_auto_mapping_frames(self):
        loaded = load_motion("00000000000a", library_root=Path("golden").parent)
        m = auto_mapping_from_motion(loaded, ["neutral", "explain", "point_camera"])
        frames = [v["frame"] for v in m["poses"].values()]
        self.assertEqual(frames[0], 0)
        self.assertGreater(frames[-1], 0)


if __name__ == "__main__":
    unittest.main()
