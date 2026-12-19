"""Library index consistency: dedupe rows, merge conflicts, validate on-disk assets.

Location: motionlib/catalog_integrity.py
Used by CI (test_catalog_index_integrity.py) and catalog rebuild safety checks.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .quality_status import (
    FAIL,
    IMPORTED,
    PENDING_VISUAL_APPROVAL,
    PRODUCTION_READY,
    QUARANTINED,
    TECHNICALLY_VALIDATED,
    _norm_legacy,
)

# Higher wins when merging duplicate rows for the same asset id (never invent statuses).
_STATUS_RANK: dict[str | None, int] = {
    PRODUCTION_READY: 100,
    TECHNICALLY_VALIDATED: 90,
    PENDING_VISUAL_APPROVAL: 80,
    IMPORTED: 50,
    QUARANTINED: 20,
    FAIL: 10,
    None: 0,
}

_CONFLICT_SCALAR_FIELDS = (
    "quality_status",
    "fps",
    "frames",
    "duration_s",
    "path",
    "schema_version",
    "license",
    "action_class",
)


def status_rank(status: str | None) -> int:
    return _STATUS_RANK.get(_norm_legacy(status), 0)


def _row_score(row: dict[str, Any]) -> tuple[int, int, int]:
    """Sort key: stronger quality, richer enrichment, more files."""
    enr = row.get("enrichment") or {}
    enr_ok = 1 if enr.get("enrichment_status") == "ok" else 0
    files = len(row.get("files") or [])
    return (status_rank(row.get("quality_status")), enr_ok, files)


def merge_asset_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Collapse duplicate catalog rows for one id (prefer stronger quality_status)."""
    if len(rows) == 1:
        return dict(rows[0])
    ordered = sorted(rows, key=_row_score, reverse=True)
    winner = dict(ordered[0])
    statuses = {_norm_legacy(r.get("quality_status")) for r in rows}
    winner["quality_status"] = max(statuses, key=status_rank)
    # Union list fields without dropping weaker metadata entirely.
    tags: set[str] = set()
    files: set[str] = set()
    refs: set[str] = set()
    for r in rows:
        tags.update(r.get("tags") or [])
        files.update(r.get("files") or [])
        refs.update(r.get("reference_files") or [])
    winner["tags"] = sorted(tags)
    winner["files"] = sorted(files)
    winner["reference_files"] = sorted(refs)
    return winner


def dedupe_index(index: dict[str, Any]) -> dict[str, Any]:
    """Return a copy with one asset row per id."""
    by_id: dict[str, list[dict[str, Any]]] = {}
    for row in index.get("assets") or []:
        aid = row.get("id")
        if not aid:
            continue
        by_id.setdefault(str(aid), []).append(row)
    merged = [merge_asset_rows(v) for k, v in sorted(by_id.items())]
    out = dict(index)
    out["assets"] = merged
    out["count"] = len(merged)
    return out


def _motion_file_exists(asset_dir: Path) -> bool:
    if (asset_dir / "motion.json").is_file():
        return True
    if (asset_dir / "body.json").is_file():
        return True
    return any(asset_dir.glob("motion*.json"))


def validate_index(
    index: dict[str, Any],
    library_root: Path | None = None,
    *,
    max_examples: int = 20,
) -> list[str]:
    """Return human-readable errors (empty list = OK)."""
    errors: list[str] = []
    assets = index.get("assets") or []
    expected = index.get("count")
    if expected is not None and int(expected) != len(assets):
        errors.append(f"count mismatch: count={expected} len(assets)={len(assets)}")

    by_id: dict[str, list[dict[str, Any]]] = {}
    for i, row in enumerate(assets):
        aid = row.get("id")
        if not aid:
            errors.append(f"row {i}: missing id")
            continue
        by_id.setdefault(str(aid), []).append(row)

    dup_ids = [k for k, v in by_id.items() if len(v) > 1]
    if dup_ids:
        sample = ", ".join(dup_ids[:max_examples])
        extra = f" (+{len(dup_ids) - max_examples} more)" if len(dup_ids) > max_examples else ""
        errors.append(f"duplicate asset ids ({len(dup_ids)}): {sample}{extra}")

    for aid, rows in by_id.items():
        if len(rows) < 2:
            continue
        for field in _CONFLICT_SCALAR_FIELDS:
            vals = set()
            for r in rows:
                v = r.get(field)
                if v is not None:
                    vals.add(json.dumps(v, sort_keys=True) if isinstance(v, (dict, list)) else v)
            if len(vals) > 1:
                errors.append(f"id {aid}: conflicting {field} across {len(rows)} rows ({len(vals)} values)")

    if library_root is not None:
        root = Path(library_root)
        for aid, rows in by_id.items():
            row = rows[0]
            rel = row.get("path") or f"assets/{aid}"
            if rel.startswith("assets/"):
                asset_dir = root / rel
            else:
                asset_dir = root / "assets" / aid
            if not asset_dir.is_dir():
                errors.append(f"id {aid}: orphan path missing on disk: {asset_dir.relative_to(root)}")
                continue
            if not _motion_file_exists(asset_dir):
                errors.append(f"id {aid}: no motion.json/body.json under {asset_dir.relative_to(root)}")

    return errors


def assert_index_valid(index: dict[str, Any], library_root: Path | None = None) -> None:
    errs = validate_index(index, library_root)
    if errs:
        raise AssertionError("library index invalid:\n" + "\n".join(errs))