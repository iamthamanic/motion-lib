#!/usr/bin/env python3
"""Aggregate WP10 ingest reports into library/reports/wp10-summary.json."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "library"
REPORTS = LIB / "reports"

SKIPPED = {
    "mixamo": "policy: local FBX only under private/mixamo/",
    "meshy": "policy: MESHY_BUDGET_CREDITS=0 / no API key",
    "kinemiq": "itch.io interactive download gate — manual inbox",
    "quaternius_ual2": "itch.io name-your-price gate for UAL2",
}


def load_report(name: str) -> dict | None:
    p = REPORTS / name
    if not p.is_file():
        return None
    return json.loads(p.read_text(encoding="utf8"))


def source_totals(report: dict | None, source: str) -> dict:
    if not report:
        return {"status": "missing_report"}
    block = (report.get("sources") or {}).get(source) or report.get("sources", {}).get(source)
    if not block and report.get("source") == source:
        block = report
    if not isinstance(block, dict):
        return {"status": "no_block"}
    keys = (
        "available",
        "downloaded",
        "clips_identified",
        "processed",
        "duplicates",
        "license_blocked",
        "tech_failed",
        "publishable",
        "quarantine",
    )
    return {k: block.get(k, 0) for k in keys}


def main() -> None:
    idx = json.loads((LIB / "index.json").read_text(encoding="utf8"))
    assets = idx.get("assets") or []
    orphans = [
        a["id"]
        for a in assets
        if not (LIB / "assets" / a["id"] / "motion.json").is_file()
    ]
    fin = load_report("import-finalize-latest.json") or {}
    dedup_path = REPORTS / "dedup-wp10.json"
    dedup = json.loads(dedup_path.read_text()) if dedup_path.is_file() else {}

    summary = {
        "schema": "motionlib.wp10_complete/1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "catalog": {
            "count": idx.get("count"),
            "schema": idx.get("schema"),
            "orphan_index_entries": len(orphans),
            "orphan_ids_sample": orphans[:20],
        },
        "sources": {
            "cmu": source_totals(load_report("import-cmu-wp10.json"), "cmu"),
            "100style": source_totals(load_report("import-100style-wp10.json"), "100style"),
            "quaternius": source_totals(load_report("import-quaternius-wp10-test.json"), "quaternius"),
            "accad": source_totals(load_report("import-accad-wp10.json"), "accad"),
        },
        "finalize_latest": fin.get("counts"),
        "dedup": {"asset_count": dedup.get("count")},
        "skipped": SKIPPED,
        "evidence": {
            "worktree": str(ROOT),
            "reports_dir": str(REPORTS),
        },
    }
    out = REPORTS / "wp10-summary.json"
    out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()