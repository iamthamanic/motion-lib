#!/usr/bin/env python3
"""WP12: motion-type matrix, agent search→shot path, regression evidence."""
from __future__ import annotations
import argparse, json, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path
REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
from motionlib.core import save
from motionlib.starter_catalog import run_entry_regression, load_starter_entry
from motionlib.storypipe_adapter import WP12_MOTION_TYPES, agent_shot_pipeline, discover_rig_profiles, dual_rig_retarget_report

def _git_head():
    try:
        return subprocess.check_output(["git","rev-parse","HEAD"], cwd=REPO, text=True).strip()
    except Exception:
        return "unknown"

def main():
    p = argparse.ArgumentParser(description="WP12 StoryPipe motion transfer proof")
    p.add_argument("--library", type=Path, default=REPO / "library")
    p.add_argument("--out-dir", type=Path, default=REPO / "benchmarks/results/wp12-storypipe")
    p.add_argument("--regression", action="store_true")
    args = p.parse_args()
    out, library = args.out_dir, args.library
    out.mkdir(parents=True, exist_ok=True)
    rigs = [REPO / "rig_profiles/small-rig.json", REPO / "rig_profiles/tall-rig.json"]
    head, utc = _git_head(), datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    rig_catalog = discover_rig_profiles()
    save(out / "rig_profiles.json", {"profiles": rig_catalog, "generated_at": utc, "git_head": head})
    matrix = []
    for role in WP12_MOTION_TYPES:
        row = agent_shot_pipeline(role, actor="KATULU", line_id=f"L_{role}", actor_instance="k", library_root=library)
        dual = dual_rig_retarget_report(row["selection"]["motion_id"], rigs, library_root=library)
        evidence = {"motion_type": role, "selection": row["selection"], "kinematics_fk": row["kinematics"],
            "clip_poses": row["provenance"].get("clip_pose_names"), "clip_key_count": len(row["clip_event"].get("keys") or []),
            "dual_rig_retarget": dual, "package_sha256": row["provenance"].get("package_sha256")}
        matrix.append(evidence)
        save(out / f"motion_{role}.json", {**row, "dual_rig_retarget": dual, "git_head": head})
    save(out / "motion_matrix.json", {"schema": "motionlib.wp12.motion_matrix/1", "generated_at": utc, "git_head": head,
        "motion_types": list(WP12_MOTION_TYPES), "rows": matrix})
    save(out / "agent_path.json", {"schema": "motionlib.wp12.agent_shot_sample/1", "git_head": head,
        "steps": ["motionlib storypipe-search", "select_motion_for_role", "discover_rig_profiles", "retarget_motion", "build_clip_event"],
        "sample": matrix[0] if matrix else {}})
    regression_doc = {"git_head": head, "entries": []}
    if args.regression:
        for role in WP12_MOTION_TYPES:
            starter_role = "regression_transition" if role == "motion_transitions" else role
            try:
                entry = load_starter_entry(starter_role, library_root=library)
            except ValueError:
                continue
            regression_doc["entries"].append(run_entry_regression(entry, library_root=library, rig_profiles=rigs))
        save(out / "starter_regression.json", regression_doc)
    print(json.dumps({"status":"ok","out":str(out),"types":len(matrix),"git_head":head}, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
