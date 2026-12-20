#!/usr/bin/env python3
"""WP14: fresh-checkout E2E — production StoryPipe path + dev regression path."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "benchmarks" / "results" / "wp14-e2e"


def _git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def _run(cmd: list[str], *, cwd: Path | None = None) -> tuple[int, str]:
    p = subprocess.run(
        cmd,
        cwd=cwd or ROOT,
        capture_output=True,
        text=True,
    )
    out = (p.stdout or "") + (p.stderr or "")
    return p.returncode, out.strip()


def _step(
    matrix: list[dict],
    *,
    phase: str,
    name: str,
    fn,
) -> None:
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
    p = argparse.ArgumentParser(description="WP14 fresh-checkout E2E proof")
    p.add_argument("--motion-id", default="00000000000a")
    p.add_argument("--ref", default="main")
    p.add_argument("--try-remote", action="store_true", help="Probe github.com raw fetch")
    p.add_argument("--skip-unit", action="store_true")
    args = p.parse_args()

    head = _git("rev-parse", "HEAD")
    branch = _git("rev-parse", "--abbrev-ref", "HEAD")
    rc, o = _run(["git", "rev-parse", "origin/goal/wp13-github"])
    origin_wp13 = o if rc == 0 else "unknown"
    rc2, o2 = _run(["git", "rev-parse", "origin/goal/wp09-integration"])
    origin_wp09 = o2 if rc2 == 0 else "unknown"

    matrix: list[dict] = []
    utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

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
                raise RuntimeError(out[-2000:] if out else "unittest failed")
            return {"note": "WP11+WP12+WP13+catalog integrity"}

        _step(matrix, phase="bootstrap", name="unittest_wp11_wp12_wp13", fn=unit_tests)

    from motionlib.catalog import search_index, load_index, CatalogFilter
    from motionlib.storypipe_adapter import (
        WP12_MOTION_TYPES,
        agent_shot_pipeline,
        retrieve_published_motion,
        auto_mapping_from_motion,
    )
    from motionlib.starter_catalog import load_starter_entry, run_entry_regression

    library = ROOT / "library"

    def prod_catalog_search():
        idx = load_index(library / "index.json")
        hits = search_index(idx, "gesture", production_only=True)
        prod = sum(1 for a in idx["assets"] if a.get("quality_status") == "PRODUCTION_READY")
        return {
            "production_ready_count": prod,
            "default_search_hits": len(hits),
            "expected_empty_when_zero_pr": prod == 0 and len(hits) == 0,
        }

    _step(matrix, phase="production", name="catalog_search_production_gate", fn=prod_catalog_search)

    def prod_agent_shot_matrix():
        rows = []
        for role in WP12_MOTION_TYPES:
            row = agent_shot_pipeline(
                role,
                actor="KATULU",
                line_id=f"L_{role}",
                actor_instance="k",
                library_root=library,
            )
            keys = len(row["clip_event"].get("keys") or [])
            if keys < 1:
                raise RuntimeError(f"{role}: no clip keys")
            rows.append({"role": role, "motion_id": row["selection"]["motion_id"], "clip_keys": keys})
        return {"motion_types": len(rows), "sample": rows[0]}

    _step(matrix, phase="production", name="agent_shot_pipeline_all_wp12_types", fn=prod_agent_shot_matrix)

    def prod_github_retrieve_local_mirror():
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "cache"
            loaded = retrieve_published_motion(
                args.motion_id,
                cache_library=cache,
                github_ref=args.ref,
                local_mirror_root=ROOT,
                library_root=Path(tmp) / "miss",
            )
            mapping = auto_mapping_from_motion(loaded, ["neutral", "emphasis"])
            poses = list((mapping.get("poses") or {}).keys())
            if not poses:
                raise RuntimeError("empty mapping")
            return {"motion_id": args.motion_id, "mapping_poses": poses, "mirror": "local_repo"}

    _step(matrix, phase="production", name="retrieve_published_motion_local_mirror", fn=prod_github_retrieve_local_mirror)

    def _motionlib_cmd(*args: str) -> list[str]:
        exe = Path(sys.executable).parent / "motionlib"
        return [str(exe) if exe.is_file() else "motionlib", *args]

    def dev_catalog_search():
        code, out = _run(
            _motionlib_cmd("catalog", "search", "walk", "--dev", "--region", "lower_body", "--limit", "5")
        )
        if code != 0:
            raise RuntimeError(out[-1500:])
        hits = [ln for ln in out.splitlines() if ln.strip().startswith("- ") or "id" in ln.lower()]
        idx = load_index(library / "index.json")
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
            raise RuntimeError("no TECHNICALLY_VALIDATED walk hits")
        return {"cli_ok": True, "python_search_count": len(dev_hits)}

    _step(matrix, phase="development", name="catalog_search_dev_wp11", fn=dev_catalog_search)

    def dev_cli_stats():
        code, out = _run(_motionlib_cmd("catalog", "stats"))
        if code != 0:
            raise RuntimeError(out)
        return {"stdout_lines": len(out.splitlines())}

    _step(matrix, phase="development", name="catalog_stats", fn=dev_cli_stats)

    def dev_starter_regression():
        rigs = [
            ROOT / "rig_profiles/small-rig.json",
            ROOT / "rig_profiles/tall-rig.json",
        ]
        entries = []
        for role in WP12_MOTION_TYPES:
            if role == "motion_transitions":
                starter_role = "regression_transition"
            else:
                starter_role = role
            try:
                entry = load_starter_entry(starter_role, library_root=library)
            except ValueError:
                continue
            rep = run_entry_regression(entry, library_root=library, rig_profiles=rigs)
            if not rep.get("package_valid"):
                raise RuntimeError(f"{starter_role}: package invalid")
            entries.append(starter_role)
        if len(entries) < 3:
            raise RuntimeError(f"too few regression entries: {entries}")
        return {"regression_roles": entries}

    _step(matrix, phase="development", name="starter_catalog_regression_harness", fn=dev_starter_regression)

    def wp12_proof_script():
        code, out = _run(
            [
                sys.executable,
                str(ROOT / "scripts/wp12_storypipe_proof.py"),
                "--library",
                str(library),
                "--out-dir",
                str(OUT / "wp12-artifacts"),
                "--regression",
            ]
        )
        if code != 0:
            raise RuntimeError(out[-2000:])
        return {"out": str(OUT / "wp12-artifacts")}

    _step(matrix, phase="development", name="wp12_storypipe_proof_regression", fn=wp12_proof_script)

    def wp13_proof_script():
        code, out = _run([sys.executable, str(ROOT / "scripts/wp13_github_proof.py"), "--motion-id", args.motion_id])
        if code != 0:
            raise RuntimeError(out[-2000:])
        return {"proof": str(ROOT / "benchmarks/results/wp13-github/e2e_proof.json")}

    _step(matrix, phase="production", name="wp13_github_proof_local_mirror", fn=wp13_proof_script)

    if args.try_remote:
        def remote_fetch_probe():
            from motionlib.github_catalog import fetch_index

            try:
                idx = fetch_index(ref=args.ref, local_root=None)
            except Exception as exc:
                return {"status": "SKIP", "reason": str(exc)}
            ids = {a["id"] for a in idx.get("assets") or []}
            if args.motion_id not in ids:
                return {
                    "status": "SKIP",
                    "reason": f"{args.motion_id} not on remote index at ref={args.ref}",
                    "remote_asset_count": len(ids),
                }
            with tempfile.TemporaryDirectory() as tmp:
                cache = Path(tmp) / "cache"
                loaded = retrieve_published_motion(
                    args.motion_id,
                    cache_library=cache,
                    github_ref=args.ref,
                    local_mirror_root=None,
                    library_root=Path(tmp) / "miss",
                )
                return {
                    "status": "PASS",
                    "motion_id": loaded.motion_id,
                    "remote_asset_count": len(ids),
                }

        row: dict = {"phase": "production", "step": "retrieve_published_motion_remote_github", "status": "FAIL"}
        try:
            detail = remote_fetch_probe()
            st = detail.pop("status", "PASS")
            row["status"] = "PASS" if st == "PASS" else "SKIP"
            row["detail"] = detail
        except Exception as exc:
            row["error"] = str(exc)
        matrix.append(row)

    failed = [r for r in matrix if r["status"] == "FAIL"]
    passed = [r for r in matrix if r["status"] == "PASS"]
    skipped = [r for r in matrix if r["status"] == "SKIP"]

    report = {
        "schema": "motionlib.wp14_fresh_e2e/1",
        "generated_at": utc,
        "git": {
            "head": head,
            "branch": branch,
            "origin_goal_wp13_github": origin_wp13,
            "origin_goal_wp09_integration": origin_wp09,
        },
        "summary": {
            "pass": len(passed),
            "fail": len(failed),
            "skip": len(skipped),
            "overall": "PASS" if not failed else "FAIL",
        },
        "matrix": matrix,
        "fresh_checkout_commands": [
            "git clone https://github.com/iamthamanic/motion-lib.git motion-lib && cd motion-lib",
            "git fetch origin goal/wp14-e2e && git checkout goal/wp14-e2e",
            "python3 -m venv .venv && source .venv/bin/activate",
            "python -m pip install . && python -m pip check",
            "python scripts/wp14_fresh_e2e.py",
            "python scripts/wp14_fresh_e2e.py --try-remote",
        ],
        "limitations": [
            "Full 100STYLE corpus is WP10; E2E uses bundled TECHNICALLY_VALIDATED + starter-catalog pins",
            "PRODUCTION_READY catalog search may be empty until visual_approved assets exist",
            "Remote GitHub fetch requires motion packages published on github.com at --ref",
            "Mono video MPJPE 53.80 mm remains FAIL; not part of WP14 gate",
            "No raw source video in published packages; local library required for full asset set offline",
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