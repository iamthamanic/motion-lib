"""WP11: recompute per-asset quality_status from on-disk validation (no threshold changes).

Location: motionlib/catalog_quality.py
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .catalog import write_index
from .core import file_digests, read, save, validate
from .import_finalize import evaluate_publish_acceptance
from .quality_status import (
    ALL_STATUSES,
    PRODUCTION_READY,
    SERIES_CANDIDATE,
    TECHNICALLY_VALIDATED,
    _norm_legacy,
    classify_quality_status,
    usage_tier,
)
from .tech_validate import measure_motion_acceptance, validate_package_integrity

SCHEMA = "motionlib.catalog_quality_audit/1"


def _visual_flags(publication: dict[str, Any] | None) -> tuple[bool, bool]:
    pub = publication or {}
    return bool(pub.get("visual_approved")), bool(pub.get("visual_review_required"))


def classify_asset_quality(asset_dir: Path) -> dict[str, Any]:
    """Derive quality_status for one library asset from live validation + acceptance."""
    asset_dir = Path(asset_dir)
    man = read(asset_dir / "manifest.json")
    validation = read(asset_dir / "validation.json")
    pub = man.get("publication") or {}
    visual_approved, visual_review_required = _visual_flags(pub)
    prior = _norm_legacy(validation.get("status"))
    pkg = validate_package_integrity(asset_dir)
    if not pkg.get("package_valid"):
        return {
            "id": man["id"],
            "error": pkg.get("error", "package_invalid"),
            "quality_status": "FAIL",
            "prior_status": prior,
        }
    motion = measure_motion_acceptance(asset_dir, quality=validation)
    acc = evaluate_publish_acceptance(asset_dir)
    acceptance_passed = acc["status"] == "PASS"
    # Re-measure jumps/FK inputs so status reflects current motion.json, not stale reports.
    measured_val = dict(validation)
    measured_val["jump_count"] = int(motion["measured"].get("implausible_joint_jumps") or 0)
    measured_val["jump_frames"] = list(motion["anatomical"].get("jump_frames") or [])
    measured_val["below_floor"] = list(motion["anatomical"].get("below_floor") or [])
    if validation.get("fk_max_error_m") is not None:
        measured_val["fk_max_error_m"] = validation.get("fk_max_error_m")
    qstatus = classify_quality_status(
        measured_val,
        publication=pub,
        acceptance_passed=acceptance_passed,
        visual_approved=visual_approved,
        prior=prior,
    )
    return {
        "id": man["id"],
        "prior_status": prior,
        "quality_status": qstatus,
        "acceptance": acc["status"],
        "technical": motion["technical"],
        "anatomical": {
            "jump_frames": motion["anatomical"].get("jump_frames") or [],
            "below_floor": motion["anatomical"].get("below_floor") or [],
        },
        "visual_approved": visual_approved,
        "visual_review_required": visual_review_required,
        "changed": prior != qstatus,
    }


def audit_library(
    library_root: Path,
    *,
    write: bool = False,
    rebuild_index: bool = True,
) -> dict[str, Any]:
    """Scan library/assets, optionally persist validation.json + manifest quality fields."""
    library_root = Path(library_root)
    assets_dir = library_root / "assets"
    rows: list[dict[str, Any]] = []
    for manifest in sorted(assets_dir.glob("*/manifest.json")):
        row = classify_asset_quality(manifest.parent)
        rows.append(row)
        if write and not row.get("error"):
            asset_dir = manifest.parent
            validation = read(asset_dir / "validation.json")
            man = read(asset_dir / "manifest.json")
            qstatus = row["quality_status"]
            validation["status"] = qstatus
            validation["jump_count"] = len(row["anatomical"]["jump_frames"])
            validation["jump_frames"] = row["anatomical"]["jump_frames"]
            validation["below_floor"] = row["anatomical"]["below_floor"]
            save(asset_dir / "validation.json", validation)
            man["quality"] = validation
            pub = man.get("publication") or {}
            if pub:
                pub["quality_status"] = qstatus
                pub["acceptance"] = row["acceptance"]
                man["publication"] = pub
            man["files"] = file_digests(asset_dir)
            save(asset_dir / "manifest.json", man)
            validate(asset_dir)

    counts = Counter(r.get("quality_status") for r in rows)
    report: dict[str, Any] = {
        "schema": SCHEMA,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "library_root": str(library_root),
        "asset_count": len(rows),
        "counts_by_status": {k: counts[k] for k in sorted(counts) if k in ALL_STATUSES or k},
        "changes": sum(1 for r in rows if r.get("changed")),
        "written": write,
        "assets": rows,
    }
    if rebuild_index:
        idx_meta = write_index(library_root, enrich=True)
        report["index"] = idx_meta
    out = library_root / "reports" / "wp11-quality-audit.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    # Slim report for git (omit per-asset technical blobs)
    slim = {k: v for k, v in report.items() if k != "assets"}
    slim["sample_changes"] = [
        {k: r[k] for k in ("id", "prior_status", "quality_status", "acceptance") if k in r}
        for r in rows
        if r.get("changed")
    ][:50]
    out.write_text(json.dumps(slim, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    report["report_path"] = str(out)
    return report


def quality_status_counts(index: dict[str, Any]) -> dict[str, int]:
    """Count assets by normalized quality_status in a catalog index."""
    c: Counter[str] = Counter()
    for row in index.get("assets") or []:
        c[_norm_legacy(row.get("quality_status")) or "IMPORTED"] += 1
    return dict(sorted(c.items()))


def usage_tier_counts(index: dict[str, Any]) -> dict[str, int]:
    tiers = {
        TECHNICALLY_VALIDATED: 0,
        SERIES_CANDIDATE: 0,
        PRODUCTION_READY: 0,
    }
    for row in index.get("assets") or []:
        t = usage_tier(row.get("quality_status"))
        if t in tiers:
            tiers[t] += 1
    return tiers