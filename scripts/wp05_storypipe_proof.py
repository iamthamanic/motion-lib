#!/usr/bin/env python3
"""WP05: build Motion-Lib clip plan + optional StoryPipe render proof."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from motionlib.core import read, save
from motionlib.storypipe_adapter import (
    apply_to_benchmark_plan,
    build_clip_event,
    build_clip_from_mapping,
    dual_rig_retarget_report,
    load_motion,
    motionlib_provenance,
    run_storypipe,
    write_render_log,
)


def main() -> int:
    p = argparse.ArgumentParser(description="WP05 StoryPipe + Motion-Lib proof")
    p.add_argument("--motion", default="00000000000a")
    p.add_argument("--library", type=Path, default=REPO / "golden")
    p.add_argument("--mapping", type=Path, default=REPO / "benchmarks/wp05/wave-katulu-map.json")
    p.add_argument("--base-plan", type=Path, default=REPO / "benchmarks/wp05/base_benchmark.plan.json")
    p.add_argument("--out-dir", type=Path, default=REPO / "benchmarks/results/wp05-storypipe")
    p.add_argument("--project", type=Path, default=Path.home() / "Downloads/storypipe/katulu-series")
    p.add_argument("--storypipe-src", type=Path, default=REPO.parent / "storypipe")
    p.add_argument("--render", action="store_true", help="run storypipe render (slow)")
    p.add_argument("--dual-rig-only", action="store_true")
    args = p.parse_args()

    out = args.out_dir
    out.mkdir(parents=True, exist_ok=True)

    # Dual-rig retarget evidence
    rig_report = dual_rig_retarget_report(
        args.motion,
        [REPO / "rig_profiles/small-rig.json", REPO / "rig_profiles/tall-rig.json"],
        library_root=args.library.parent if (args.library / "manifest.json").is_file() else args.library,
    )
    save(out / "dual_rig_retarget.json", rig_report)

    if args.dual_rig_only:
        print(json.dumps({"dual_rig": rig_report}, indent=2))
        return 0

    library_root = args.library
    if (library_root / "00000000000a").is_dir():
        library_root = library_root.parent
    if library_root.name == "assets":
        library_root = library_root.parent

    loaded = load_motion(args.motion, library_root=library_root)
    frag = build_clip_from_mapping(
        loaded,
        args.mapping,
        actor="KATULU",
        line="L1",
    )
    clip_ev = build_clip_event(frag, actor_instance="k", line_id="L1")
    prov = motionlib_provenance(loaded, rig="katulu_rig2")
    prov["clip_value"] = clip_ev["value"]
    prov["pose_key_count"] = len(clip_ev["keys"])

    base = read(args.base_plan)
    plan = apply_to_benchmark_plan(base, clip_ev, shot_id="S1", provenance=prov)
    plan_path = out / "WP05_MOTIONLIB.plan.json"
    save(plan_path, plan)
    save(out / "motionlib_clip_fragment.json", frag)

    log_entry = {
        "motion_id": loaded.motion_id,
        "version": loaded.version,
        "rig": "katulu_rig2",
        "rig_profiles_tested": [r["rig"] for r in rig_report["rigs"]],
        "quality_status": loaded.quality_status,
        "package_sha256": loaded.package_sha256,
        "clip": clip_ev["value"],
        "plan": str(plan_path),
    }
    write_render_log(out / "motionlib_render_log.json", [log_entry])

    result = {"status": "plan_ok", "plan": str(plan_path), "motionlib": prov}
    if args.render:
        if not args.project.is_dir():
            result["render"] = {"skipped": True, "reason": f"project missing: {args.project}"}
        else:
            episodes = args.project / "episodes"
            episodes.mkdir(parents=True, exist_ok=True)
            deployed = episodes / "WP05_MOTIONLIB.plan.json"
            save(deployed, plan)
            sp = run_storypipe(
                deployed,
                project_root=args.project,
                command="render",
                storypipe_src=args.storypipe_src,
                timeout_s=900,
            )
            result["render"] = sp
            if sp.get("run"):
                log_entry["storypipe_run"] = sp["run"]
                log_entry["trace"] = sp.get("trace")
                write_render_log(out / "motionlib_render_log.json", [log_entry])
            save(out / "render_result.json", sp)

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result.get("status") == "plan_ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())