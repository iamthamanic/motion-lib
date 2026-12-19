#!/usr/bin/env python3
"""WP13: prove HTTP fetch from GitHub raw (no local mirror / no full clone)."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "benchmarks" / "results" / "wp13-remote"
DEFAULT_REPO = "iamthamanic/motion-lib"


def main() -> int:
    p = argparse.ArgumentParser(description="WP13 remote GitHub catalog fetch proof")
    p.add_argument("--motion-id", default="c013abad0001", help="Newly published proof asset")
    p.add_argument("--baseline-id", default="00000000000a", help="Existing demo on main")
    p.add_argument("--ref", required=True, help="Git branch or tag on GitHub (must be pushed)")
    p.add_argument("--repo", default=DEFAULT_REPO)
    p.add_argument(
        "--also-main-baseline",
        action="store_true",
        help="Also fetch baseline-id from ref main (proves sparse fetch, not clone)",
    )
    args = p.parse_args()

    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    branch = subprocess.check_output(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=ROOT, text=True
    ).strip()

    from motionlib.github_catalog import GitHubCatalogClient, raw_content_url

    client = GitHubCatalogClient(repo=args.repo, ref=args.ref, local_root=None)
    index_url = raw_content_url(args.repo, args.ref, "library/index.json")
    idx = client.fetch_index()
    row = client.catalog_row(args.motion_id, index=idx)

    proof_motions: list[dict] = []
    with tempfile.TemporaryDirectory(prefix="wp13-remote-") as tmp:
        cache = Path(tmp) / "cache"
        for mid in [args.motion_id]:
            meta = client.fetch_asset(mid, cache / "assets", skip_existing=False)
            meta2 = client.fetch_asset(mid, cache / "assets", skip_existing=True)
            proof_motions.append(
                {
                    "motion_id": mid,
                    "first_fetch": meta,
                    "second_fetch_idempotent": meta2.get("idempotent"),
                    "remote_manifest_url": raw_content_url(
                        args.repo, args.ref, f"library/assets/{mid}/manifest.json"
                    ),
                }
            )

        if args.also_main_baseline:
            main_client = GitHubCatalogClient(repo=args.repo, ref="main", local_root=None)
            try:
                main_client.catalog_row(args.baseline_id)
                bmeta = main_client.fetch_asset(
                    args.baseline_id, cache / "assets-main", skip_existing=False
                )
                proof_motions.append(
                    {
                        "motion_id": args.baseline_id,
                        "ref": "main",
                        "first_fetch": bmeta,
                        "remote_manifest_url": raw_content_url(
                            args.repo, "main", f"library/assets/{args.baseline_id}/manifest.json"
                        ),
                    }
                )
            except Exception as exc:  # noqa: BLE001 — proof script
                proof_motions.append(
                    {"motion_id": args.baseline_id, "ref": "main", "error": str(exc)}
                )

    proof = {
        "schema": "motionlib.wp13_remote_proof/1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git": {"head": head, "branch": branch, "remote_ref": args.ref},
        "remote": {
            "repo": args.repo,
            "index_url": index_url,
            "fetch_transport": "urllib → raw.githubusercontent.com (no git clone)",
            "local_mirror": False,
        },
        "catalog": {
            "schema": idx.get("schema"),
            "count": idx.get("count"),
            "proof_row": {
                "id": row.get("id"),
                "title": row.get("title"),
                "usage_tier": row.get("usage_tier"),
                "quality_status": row.get("quality_status"),
                "schema_version": row.get("schema_version"),
            },
        },
        "motions": proof_motions,
        "checksum_ok": all(
            m.get("first_fetch", {}).get("motion_sha256") for m in proof_motions if "error" not in m
        ),
        "limitations": [
            "main branch may have fewer assets until RC merge; proof ref is the publish branch",
            "Branch protection on main blocks direct agent push — use goal/wp13-remote-fetch or PR",
            "No source.* video fetched; manifest file list only",
            "raw.githubusercontent.com CDN cache may lag ~1–5 min after push",
            "WP11 SERIES_CANDIDATE merged on branch; full RC integration pending merge to release-candidate-99",
        ],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "remote_fetch_proof.json"
    path.write_text(json.dumps(proof, indent=2) + "\n", encoding="utf8")
    print(json.dumps(proof, indent=2))
    return 0 if proof["checksum_ok"] else 1


if __name__ == "__main__":
    sys.exit(main())