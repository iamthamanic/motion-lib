#!/usr/bin/env python3
"""WP12 real render: FK joint transfer + StoryPipe PNG/MP4."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from motionlib.core import save
from motionlib.storypipe_adapter import (
    WP12_MOTION_TYPES,
    agent_shot_pipeline,
    build_transition_motion,
    load_motion,
    pick_compatible_rig_profile,
    select_motion_for_role,
)
from motionlib.storypipe_fk import build_fk_transfer_sidecar
from motionlib.storypipe_render import build_and_render_motion


_SP = Path("/Users/halteverbotsocialmacpro/Desktop/arsvivai/2-DEV-PROJEKTE/storypipe")


STORYPIPE_REQUIRED_BRANCH = "integration/motionlib-wp12"


def _heads(storypipe_src: Path) -> dict[str, str]:
    sp_branch = (
        subprocess.check_output(["git", "branch", "--show-current"], cwd=storypipe_src, text=True).strip()
        or "HEAD"
    )
    sp_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=storypipe_src, text=True).strip()
    return {
        "motion_lib": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO, text=True).strip(),
        "storypipe": sp_sha,
        "storypipe_branch": sp_branch,
        "storypipe_required_branch": STORYPIPE_REQUIRED_BRANCH,
    }


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--library", type=Path, default=REPO / "library")
    p.add_argument("--out-dir", type=Path, default=REPO / "benchmarks/results/wp12-real-render")
    p.add_argument("--katulu-library", type=Path, default=Path.home() / "storypipe-private/katulu-series-rig2/library")
    p.add_argument("--storypipe-src", type=Path, default=_SP)
    p.add_argument("--max-frames", type=int, default=48)
    p.add_argument("--stride", type=int, default=2)
    p.add_argument("--render", action="store_true")
    args = p.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    prof, _ = pick_compatible_rig_profile([REPO / "rig_profiles/small-rig.json"])
    roles = list(WP12_MOTION_TYPES) + ["run"]
    rows = []
    for role in roles:
        row: dict = {"motion_type": role}
        try:
            if role == "motion_transitions":
                loaded, _ = build_transition_motion("sit", "stand_up", library_root=args.library)
            else:
                br = "walk" if role == "run" else role
                sel = select_motion_for_role(br, library_root=args.library)
                loaded = load_motion(sel["motion_id"], library_root=args.library)
                row["selection"] = sel
            pmap = agent_shot_pipeline(
                role if role in WP12_MOTION_TYPES else "walk",
                actor="KATULU",
                line_id=f"L_{role}",
                actor_instance="k",
                library_root=args.library,
            )
            row["pose_map_approx"] = {
                "clip_keys": len(pmap["clip_event"].get("keys") or []),
                "poses": pmap["provenance"].get("clip_pose_names"),
            }
            role_dir = args.out_dir / role
            role_dir.mkdir(parents=True, exist_ok=True)
            sc = build_fk_transfer_sidecar(loaded.path, prof, max_frames=args.max_frames, stride=args.stride)
            save(role_dir / "fk_transfer_sidecar.json", sc)
            row["fk_joint_transfer"] = sc["verification"]
            row["transfer_mode"] = sc["transfer_mode"]
            if args.render and args.katulu_library.is_dir():
                rend = build_and_render_motion(
                    loaded.path,
                    prof,
                    role_dir,
                    library_root=args.katulu_library,
                    max_frames=args.max_frames,
                    stride=args.stride,
                    body_walk=role in ("walk", "run", "motion_transitions"),
                    storypipe_src=args.storypipe_src,
                )["render"]
                row["render_paths"] = {
                    "mp4": rend.get("mp4"),
                    "first_frame": rend.get("first_frame"),
                    "frames_dir": rend.get("frames_dir"),
                }
            row["status"] = "ok"
        except Exception as exc:
            row["status"] = "error"
            row["error"] = str(exc)
        rows.append(row)

    summary = {
        "schema": "motionlib.wp12.real_render_matrix/1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git": _heads(args.storypipe_src),
        "limits": {
            "max_frames": args.max_frames,
            "stride": args.stride,
            "rig_profile": "rig_profiles/small-rig.json",
            "katulu_library": str(args.katulu_library),
            "storypipe_src": str(args.storypipe_src),
        },
        "rows": rows,
    }
    save(args.out_dir / "render_matrix.json", summary)
    print(json.dumps({"ok": True, "out": str(args.out_dir)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())