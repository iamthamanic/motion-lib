"""Shared package integrity + technical motion acceptance (WP03).

Package checksum/schema success is separate from anatomical acceptance metrics.
Location: motionlib/tech_validate.py
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from .acceptance import FAIL, NOT_APPLICABLE, applicability_from_validation, evaluate, from_validation
from .core import read, validate
from .quality import audit
from .quality_status import PRODUCTION_READY, SERIES_CANDIDATE, TECHNICALLY_VALIDATED, technical_checks
from .rig import fk

_ENFORCED_QUALITY = frozenset({TECHNICALLY_VALIDATED, SERIES_CANDIDATE, PRODUCTION_READY})


def validate_package_integrity(path: Path) -> dict[str, Any]:
    """Checksums + rig schema only."""
    path = Path(path)
    try:
        quality = validate(path)
        return {"id": path.name, "package_valid": True, "quality": quality}
    except Exception as e:
        return {"id": path.name, "package_valid": False, "error": str(e)}


def measure_motion_acceptance(path: Path, *, quality: dict | None = None) -> dict[str, Any]:
    """Recompute anatomical audit + acceptance (joint jumps enforced)."""
    path = Path(path)
    motion = read(path / "motion.json")
    root = np.asarray(motion["root"])
    rot = np.asarray(motion["rotations"])
    offs = np.asarray(motion.get("offsets") or [], float)
    pts = fk(root, rot, offs) if offs.size else fk(root, rot)
    anatomical = audit(pts, motion["fps"], None)
    qdict = quality if quality is not None else read(path / "validation.json")
    measured = from_validation(qdict if isinstance(qdict, dict) else {})
    app = applicability_from_validation(qdict if isinstance(qdict, dict) else {})
    for k in ("synthetic_3d_mpjpe_mm", "real_mono_mpjpe_mm", "real_multicam_mpjpe_mm"):
        app.setdefault(k, NOT_APPLICABLE)
    for k in ("hand_object_contact_mm", "unintended_penetration_mm", "person_id_swaps"):
        if measured.get(k) is None:
            app.setdefault(k, NOT_APPLICABLE)
    if measured.get("implausible_joint_jumps") is None:
        measured["implausible_joint_jumps"] = int(len(anatomical.get("jump_frames") or []))
    acc = evaluate({"package_valid": True}, measured, applicability=app)
    tech = technical_checks(qdict if isinstance(qdict, dict) else {})
    return {
        "acceptance": acc,
        "anatomical": anatomical,
        "technical": tech,
        "measured": measured,
    }


def validate_asset(path: Path) -> dict[str, Any]:
    """Full row for CI reports."""
    path = Path(path)
    if any(path.glob("source.*")):
        return {"id": path.name, "error": "source video must not ship in library asset"}
    pkg = validate_package_integrity(path)
    if not pkg.get("package_valid"):
        return {**pkg, "acceptance": {"status": FAIL}}
    motion = measure_motion_acceptance(path, quality=pkg.get("quality"))
    is_golden = "golden" in str(path)
    qstat = (pkg.get("quality") or {}).get("status") if isinstance(pkg.get("quality"), dict) else None
    enforce_acceptance = is_golden or qstat in _ENFORCED_QUALITY
    releasable = (
        motion["acceptance"]["status"] != FAIL
        and motion["technical"]["passed"]
        and not (is_golden and motion["anatomical"].get("jump_frames"))
    )
    return {
        "id": path.name,
        "package_valid": True,
        **motion,
        "releasable": releasable,
        "acceptance_enforced": enforce_acceptance,
    }