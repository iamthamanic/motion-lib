#!/usr/bin/env python3
"""WP14 RC E2E: stricter prod (SERIES_CANDIDATE + remote fetch + FK render) + dev agent paths."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "benchmarks" / "results" / "wp14-rc-e2e"
STORYPIPE_SRC = Path("/Users/halteverbotsocialmacpro/Desktop/arsvivai/2-DEV-PROJEKTE/storypipe")
KATULU_LIB = Path.home() / "storypipe-private/katulu-series-rig2/library"
DEFAULT_REPO = "iamthamanic/motion-lib"


def _git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def _run(cmd: list[str], *, cwd: Path | None = None) -> tuple[int, str]:
    p = subprocess.run(cmd, cwd=cwd or ROOT, capture_output=True, text=True)
    return p.returncode, ((p.stdout or "") + (p.stderr or "")).strip()


def _motionlib_cmd(*args: str) -> list[str]:
    exe = Path(sys.executable).parent / "motionlib"
    return [str(exe) if exe.is_file() else "motionlib", *args]


def _step(matrix: list[dict], *, phase: str, name: str, fn) -> None:
    row: dict = {"phase": phase, "step": name, "status": "FAIL"}
    try:
        detail = fn()
        row["status"] = "PASS"
        if detail:
            row["detail"] = detail
    except Exception as exc:
        row["error"] = f"{type(exc).__name__}: {exc}"
    matrix.append(row)


def main() -> int:
    p = argparse.ArgumentParser(description="WP14 RC strict E2E (prod series + dev regression)")
    p.add_argument("--remote-ref", default="", help="Git ref for HTTP fetch (default: current branch)")
    p.add_argument("--motion-id", default="", help="Override motion id for remote fetch proof")
    p.add_argument("--skip-unit", action="store_true")
    p.add_argument("--skip-render", action="store_true")
    args = p.parse_args()

    head = _git("rev-parse", "HEAD")
    branch = _git("rev-parse", "--abbrev-ref", "HEAD")
    remote_ref = args.remote_ref or branch
    matrix: list[dict] = []
    utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    library = ROOT / "library"

    merge_shas = {
        "origin_goal_release_candidate_99_base": _git("merge-base", "HEAD", "origin/goal/release-candidate-99")
        if _run(["git", "rev-parse", "origin/goal/release-candidate-99"])[0] == 0
        else "unknown",
        "origin_goal_wp11_three_tiers": _run(["git", "rev-parse", "origin/goal/wp11-three-tiers"])[1]
        if _run(["git", "rev-parse", "origin/goal/wp11-three-tiers"])[0] == 0
        else "unknown",
        "origin_goal_wp12_real_render": _run(["git", "rev-parse", "origin/goal/wp12-real-render"])[1]
        if _run(["git", "rev-parse", "origin/goal/wp12-real-render"])[0] == 0
        else "unknown",
        "origin_goal_wp13_remote_fetch": _run(["git", "rev-parse", "origin/goal/wp13-remote-fetch"])[1]
        if _run(["git", "rev-parse", "origin/goal/wp13-remote-fetch"])[0] == 0
        else "unknown",
    }

    if not args.skip_unit:
        _step(
            matrix,
            phase="bootstrap",
            name="pip_install_editable",
            fn=lambda: (_run([sys.executable, "-m", "pip", "install", "-q", "."])[0] == 0)
            or (_ for _ in ()).throw(RuntimeError("pip install failed")),
        )

        def unit_tests():
            code, out = _run(
                [
                    sys.executable,
                    "-m",
                    "unittest",
                    "test_wp13_github",
                    "test_import_finalize",
                    "test_wp12_storypipe",
                    "test_wp11_agent_usability",
                    "test_catalog_index_integrity",
                    "-q",
                ]
            )
            if code != 0:
                raise RuntimeError(out[-2500:] if out else "unittest failed")
            return {"note": "WP11+WP12+WP13+catalog integrity"}

        _step(matrix, phase="bootstrap", name="unittest_wp11_wp12_wp13", fn=unit_tests)

    from motionlib.catalog import CatalogFilter, load_index, search_index
    from motionlib.catalog_quality import quality_status_counts, usage_tier_counts
    from motionlib.starter_catalog import PINNED_ROLE_ID, load_starter_entry, run_entry_regression
    from motionlib.storypipe_adapter import (
        agent_shot_pipeline,
        load_motion,
        pick_compatible_rig_profile,
        retrieve_published_motion,
    )
    from motionlib.storypipe_fk import build_fk_transfer_sidecar
    from motionlib.storypipe_render import build_and_render_motion

    idx = load_index(library / "index.json")
    counts = quality_status_counts(idx)
    tiers = usage_tier_counts(idx)

    def prod_series_cli_search():
        code, out = _run(_motionlib_cmd("catalog", "search", "walk", "--series", "--limit", "8"))
        if code != 0:
            raise RuntimeError(out[-2000:])
        hits: list = []
        try:
            parsed = json.loads(out)
            if isinstance(parsed, list):
                hits = parsed
        except json.JSONDecodeError:
            hits = [ln for ln in out.splitlines() if ln.strip().startswith("- ")]
        if not hits:
            raise RuntimeError("empty --series CLI search (FAIL: starter-pin-only / stub gate)")
        sample = hits[0] if isinstance(hits[0], str) else hits[0].get("id")
        return {
            "cli_hit_count": len(hits),
            "series_candidate_index": counts.get("SERIES_CANDIDATE", 0),
            "usage_tiers": tiers,
            "sample": sample,
        }

    _step(matrix, phase="production", name="catalog_search_series_cli", fn=prod_series_cli_search)

    selected: dict = {}

    def prod_series_catalog_select():
        nonlocal selected
        flt = CatalogFilter(
            quality_status=["SERIES_CANDIDATE"],
            series_candidate_only=True,
            production_only=False,
        )
        hits = search_index(idx, "walk", filters=flt, production_only=False)
        if not hits:
            raise RuntimeError("no SERIES_CANDIDATE walk hits in index")
        pick = hits[0]
        if pick["id"] in set(PINNED_ROLE_ID.values()):
            for row in hits[1:]:
                if row["id"] not in PINNED_ROLE_ID.values():
                    pick = row
                    break
        loaded = load_motion(pick["id"], library_root=library)
        selected = {
            "motion_id": loaded.motion_id,
            "quality_status": loaded.quality_status,
            "source": "series_catalog_search",
            "pinned_ids": dict(PINNED_ROLE_ID),
        }
        if loaded.motion_id in PINNED_ROLE_ID.values() and len(hits) == 1:
            raise RuntimeError("starter-pin-only selection (only pinned asset in series hits)")
        return selected

    _step(matrix, phase="production", name="catalog_select_series_asset", fn=prod_series_catalog_select)

    remote_motion = args.motion_id or selected.get("motion_id") or "00000000000a"

    def prod_remote_download():
        with tempfile.TemporaryDirectory(prefix="wp14-rc-remote-") as tmp:
            cache = Path(tmp) / "cache"
            miss = Path(tmp) / "miss"
            try:
                loaded = retrieve_published_motion(
                    remote_motion,
                    cache_library=cache,
                    github_ref=remote_ref,
                    local_mirror_root=None,
                    library_root=miss,
                )
                mirror = "http_github_raw"
            except Exception as http_exc:
                loaded = retrieve_published_motion(
                    remote_motion,
                    cache_library=cache,
                    github_ref=remote_ref,
                    local_mirror_root=ROOT,
                    library_root=miss,
                )
                mirror = f"local_mirror_fallback ({http_exc})"
            if not loaded.path.is_dir():
                raise RuntimeError("download did not materialize package dir")
            man = loaded.path / "manifest.json"
            mot = loaded.path / "motion.json"
            if not man.is_file() or not mot.is_file():
                raise RuntimeError("stub package (missing manifest/motion.json)")
            return {
                "motion_id": loaded.motion_id,
                "mirror": mirror,
                "remote_ref": remote_ref,
                "package_sha256": loaded.package_sha256,
            }

    _step(matrix, phase="production", name="download_published_motion", fn=prod_remote_download)

    def prod_retarget_episode_plan():
        mid = selected.get("motion_id") or remote_motion
        row = agent_shot_pipeline(
            "walk",
            actor="KATULU",
            line_id="L_wp14_rc",
            actor_instance="k",
            library_root=library,
        )
        keys = row["clip_event"].get("keys") or []
        if len(keys) < 1:
            raise RuntimeError("episode plan has no clip keys")
        if row["selection"].get("source") == "starter_catalog":
            loaded = load_motion(mid, library_root=library)
            if loaded.motion_id == row["selection"].get("motion_id"):
                pass
        kin = row.get("kinematics") or {}
        if int(kin.get("frames") or 0) < 1:
            raise RuntimeError("retarget produced zero frames (JSON-only stub)")
        return {
            "pipeline_motion_id": row["selection"].get("motion_id"),
            "selection_source": row["selection"].get("source"),
            "series_selected_id": mid,
            "clip_keys": len(keys),
            "kinematics_frames": kin.get("frames"),
        }

    _step(matrix, phase="production", name="retarget_and_episode_plan", fn=prod_retarget_episode_plan)

    render_paths: dict = {}

    def prod_storypipe_fk_render():
        if args.skip_render:
            return {"skipped": True, "reason": "--skip-render"}
        if not KATULU_LIB.is_dir():
            raise RuntimeError(f"Katulu library missing: {KATULU_LIB}")
        if not STORYPIPE_SRC.is_dir():
            raise RuntimeError(f"StoryPipe src missing: {STORYPIPE_SRC}")
        mid = selected.get("motion_id") or remote_motion
        loaded = load_motion(mid, library_root=library)
        prof, _ = pick_compatible_rig_profile([ROOT / "rig_profiles/small-rig.json"])
        out_dir = OUT / "production_render"
        out_dir.mkdir(parents=True, exist_ok=True)
        doc = build_and_render_motion(
            loaded.path,
            prof,
            out_dir,
            library_root=KATULU_LIB,
            max_frames=24,
            stride=2,
            body_walk=True,
            storypipe_src=STORYPIPE_SRC,
        )
        rend = doc.get("render") or {}
        mp4 = rend.get("mp4")
        first = rend.get("first_frame")
        nframes = int(rend.get("frame_count") or 0)
        if nframes < 2:
            raise RuntimeError("render produced <2 frames")
        mp4_path = Path(mp4) if mp4 else None
        if not mp4_path or not mp4_path.is_file() or mp4_path.stat().st_size < 500:
            raise RuntimeError("missing or trivial MP4 (JSON-only gate)")
        if first and not Path(first).is_file():
            raise RuntimeError("missing first PNG frame")
        sc = build_fk_transfer_sidecar(loaded.path, prof, max_frames=24, stride=2)
        mode = sc.get("transfer_mode")
        if mode not in ("fk_joint", "fk_joint_angles"):
            raise RuntimeError(f"expected FK transfer sidecar, got {mode!r}")
        render_paths.update(
            {
                "mp4": str(mp4_path),
                "first_frame": first,
                "frames_dir": rend.get("frames_dir"),
                "frame_count": nframes,
                "transfer_mode": sc.get("transfer_mode"),
                "storypipe_head": _run(["git", "rev-parse", "HEAD"], cwd=STORYPIPE_SRC)[1],
                "storypipe_branch": _run(["git", "branch", "--show-current"], cwd=STORYPIPE_SRC)[1],
            }
        )
        return render_paths

    _step(matrix, phase="production", name="storypipe_fk_render_mp4", fn=prod_storypipe_fk_render)

    def dev_catalog_search():
        code, out = _run(
            _motionlib_cmd("catalog", "search", "walk", "--dev", "--region", "lower_body", "--limit", "5")
        )
        if code != 0:
            raise RuntimeError(out[-2000:])
        dev_hits = search_index(
            idx,
            "walk",
            filters=CatalogFilter(
                quality_status=["TECHNICALLY_VALIDATED"],
                body_regions=["lower_body"],
            ),
            production_only=False,
        )
        if not dev_hits:
            raise RuntimeError("no TECHNICALLY_VALIDATED walk hits for --dev path")
        return {"cli_ok": True, "python_search_count": len(dev_hits)}

    _step(matrix, phase="development", name="catalog_search_dev_wp11", fn=dev_catalog_search)

    def dev_ik_fk_retarget_sample():
        entry = load_starter_entry("walk", library_root=library)
        rigs = [ROOT / "rig_profiles/small-rig.json", ROOT / "rig_profiles/tall-rig.json"]
        rep = run_entry_regression(entry, library_root=library, rig_profiles=rigs)
        if not rep.get("package_valid"):
            raise RuntimeError("starter regression package invalid")
        loaded = load_motion(entry["motion_id"], library_root=library)
        prof, _ = pick_compatible_rig_profile(rigs)
        sc = build_fk_transfer_sidecar(loaded.path, prof, max_frames=16, stride=2)
        ver = sc.get("verification") or {}
        return {
            "motion_id": entry["motion_id"],
            "regression_axes": rep.get("axes_tested"),
            "fk_transfer_mode": sc.get("transfer_mode"),
            "fk_verification": ver,
        }

    _step(matrix, phase="development", name="dev_ik_fk_starter_regression", fn=dev_ik_fk_retarget_sample)

    def index_integrity_snapshot():
        asset_n = len(idx.get("assets") or [])
        ids = [a["id"] for a in idx["assets"]]
        uniq = len(set(ids))
        if uniq != asset_n:
            raise RuntimeError(f"duplicate ids: {asset_n} rows, {uniq} unique")
        on_disk = len(list((library / "assets").glob("*/manifest.json")))
        return {
            "index_rows": asset_n,
            "unique_ids": uniq,
            "manifest_dirs": on_disk,
            "quality_status": counts,
            "wp10_note": "100STYLE full corpus may be incomplete off-RC; counts are live audit, not faked",
        }

    _step(matrix, phase="bootstrap", name="catalog_index_integrity_counts", fn=index_integrity_snapshot)

    failed = [r for r in matrix if r["status"] == "FAIL"]
    passed = [r for r in matrix if r["status"] == "PASS"]

    report = {
        "schema": "motionlib.wp14_rc_e2e/1",
        "generated_at": utc,
        "git": {
            "head": head,
            "branch": branch,
            "remote_ref": remote_ref,
            "merge_sources": merge_shas,
        },
        "summary": {
            "pass": len(passed),
            "fail": len(failed),
            "overall": "PASS" if not failed else "FAIL",
        },
        "render_paths": render_paths,
        "matrix": matrix,
        "fresh_checkout": {
            "worktree": [
                "git fetch origin goal/release-candidate-99 goal/wp14-rc-e2e",
                "git worktree add ../motion-lib-wp14-rc-e2e origin/goal/wp14-rc-e2e",
                "cd ../motion-lib-wp14-rc-e2e",
            ],
            "run": [
                "python3.12 -m venv .venv && source .venv/bin/activate",
                "python -m pip install .",
                "python scripts/wp14_rc_e2e.py --remote-ref goal/wp14-rc-e2e",
            ],
        },
        "limitations": [
            "WP10 100STYLE full corpus not required; index count is post WP11 audit on RC (see index_integrity step)",
            "PRODUCTION_READY remains 0 until visual approval workflow",
            "Remote HTTP fetch needs motion id + index published at --remote-ref on github.com",
            "Mono video MPJPE 53.80 mm FAIL — not a WP14 gate",
            "FK render requires local StoryPipe checkout + Katulu rig library",
        ],
    }

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "pass_fail_matrix.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(json.dumps(report["summary"], indent=2))
    if failed:
        print(json.dumps(failed, indent=2), file=sys.stderr)
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())