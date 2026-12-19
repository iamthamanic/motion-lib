#!/usr/bin/env python3
"""WP13: prove publish → GitHub mirror fetch → StoryPipe adapter load."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "benchmarks" / "results" / "wp13-github"


def main() -> int:
    p = argparse.ArgumentParser(description="WP13 GitHub library E2E proof (local mirror)")
    p.add_argument("--motion-id", default="00000000000a")
    p.add_argument("--ref", default="main")
    p.add_argument("--remote", action="store_true", help="Fetch from github.com instead of local mirror")
    args = p.parse_args()

    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    branch = subprocess.check_output(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=ROOT, text=True).strip()

    from motionlib.github_catalog import GitHubCatalogClient, fetch_index
    from motionlib.storypipe_adapter import auto_mapping_from_motion, retrieve_published_motion

    mirror = None if args.remote else ROOT
    idx = fetch_index(ref=args.ref, local_root=mirror)
    row = next(a for a in idx["assets"] if a["id"] == args.motion_id)

    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        cache = Path(tmp) / "cache"
        loaded = retrieve_published_motion(
            args.motion_id,
            cache_library=cache,
            github_ref=args.ref,
            local_mirror_root=mirror,
            library_root=Path(tmp) / "miss",
        )
        mapping = auto_mapping_from_motion(loaded, ["neutral", "emphasis"])
        client = GitHubCatalogClient(ref=args.ref, local_root=mirror)
        fetch_meta = client.fetch_asset(args.motion_id, cache / "assets")

    proof = {
        "schema": "motionlib.wp13_github_proof/1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git": {"head": head, "branch": branch, "ref": args.ref},
        "motion_id": args.motion_id,
        "catalog_row": {
            "quality_status": row.get("quality_status"),
            "version": row.get("schema_version"),
            "files": row.get("files"),
        },
        "fetch": fetch_meta,
        "storypipe": {
            "mapping_poses": list((mapping.get("poses") or {}).keys()),
            "motion_id_in_mapping": next(iter((mapping.get("poses") or {}).values()), {}).get("id"),
        },
        "limitations": [
            "E2E import on CI uses small CMU subset; WP10 continues 100STYLE batch ingest",
            "Remote fetch requires published assets on GitHub at ref",
            "No raw source video in published packages",
        ],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "e2e_proof.json"
    path.write_text(json.dumps(proof, indent=2) + "\n", encoding="utf8")
    print(json.dumps(proof, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())