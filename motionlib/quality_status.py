"""Distinct library motion quality lifecycle statuses (WP03).

Statuses: IMPORTED → TECHNICALLY_VALIDATED → PRODUCTION_READY / PENDING_VISUAL_APPROVAL,
or QUARANTINED / FAIL. Do not conflate with acceptance PASS/FAIL/NOT_TESTED.
Location: motionlib/quality_status.py
"""

from __future__ import annotations

from typing import Any

IMPORTED = "IMPORTED"
TECHNICALLY_VALIDATED = "TECHNICALLY_VALIDATED"
PRODUCTION_READY = "PRODUCTION_READY"
PENDING_VISUAL_APPROVAL = "PENDING_VISUAL_APPROVAL"
QUARANTINED = "QUARANTINED"
FAIL = "FAIL"

ALL_STATUSES = frozenset(
    {
        IMPORTED,
        TECHNICALLY_VALIDATED,
        PRODUCTION_READY,
        PENDING_VISUAL_APPROVAL,
        QUARANTINED,
        FAIL,
    }
)

_LEGACY_NEEDS_REVIEW = "needs_review"


def _norm_legacy(status: str | None) -> str | None:
    if not status:
        return None
    s = str(status).strip()
    if s == _LEGACY_NEEDS_REVIEW:
        return PENDING_VISUAL_APPROVAL
    return s.upper().replace("-", "_").replace(" ", "_")


def technical_checks(validation: dict[str, Any]) -> dict[str, Any]:
    """Reproducible anatomical / package-local checks (no external GT)."""
    jumps = int(
        validation.get("jump_count")
        if validation.get("jump_count") is not None
        else len(validation.get("jump_frames") or [])
    )
    below = list(validation.get("below_floor") or [])
    fk_max = validation.get("fk_max_error_m")
    # solve() vs raw mocap points; motion acceptance uses FK trajectory smoothness.
    fk_bad = fk_max is not None and float(fk_max) > 1.25
    return {
        "implausible_joint_jumps": jumps,
        "below_floor_frames": len(below),
        "fk_max_error_m": fk_max,
        "passed": jumps == 0 and len(below) == 0 and not fk_bad,
    }


def classify_quality_status(
    validation: dict[str, Any],
    *,
    publication: dict[str, Any] | None = None,
    acceptance_passed: bool | None = None,
    visual_approved: bool = False,
    prior: str | None = None,
) -> str:
    """Assign a single catalog status from validation + optional acceptance."""
    pub = publication or {}
    if pub.get("visibility") == "quarantine" or pub.get("status") == "quarantine":
        return QUARANTINED

    tech = technical_checks(validation)
    if not tech["passed"]:
        return FAIL

    # Series pipeline queue: explicit flag only (never inferred from legacy needs_review).
    if (
        tech["passed"]
        and acceptance_passed is True
        and pub.get("visual_review_required")
        and not visual_approved
    ):
        return PENDING_VISUAL_APPROVAL

    if prior in (PRODUCTION_READY, PENDING_VISUAL_APPROVAL) and visual_approved:
        if acceptance_passed is True:
            return PRODUCTION_READY
        return PENDING_VISUAL_APPROVAL

    if acceptance_passed is True and visual_approved:
        return PRODUCTION_READY

    # Tech-clean imports without full production acceptance stay validated, not releasable.
    if tech["passed"]:
        return TECHNICALLY_VALIDATED

    return IMPORTED


def is_production_selectable(status: str | None) -> bool:
    """Catalog / StoryPipe gate: only explicit production-ready assets."""
    return _norm_legacy(status) == PRODUCTION_READY


def is_development_selectable(status: str | None) -> bool:
    """Agent dev path: technically validated motions (not series production)."""
    return _norm_legacy(status) == TECHNICALLY_VALIDATED


def map_validation_report_status(
    validation: dict[str, Any],
    *,
    publication: dict[str, Any] | None = None,
    source_engine: str | None = None,
) -> str:
    """Status string stored on validation.json for imports and reprocess."""
    prior = _norm_legacy(validation.get("status"))
    if source_engine == "motionlib-importer" and prior in (None, IMPORTED, PENDING_VISUAL_APPROVAL, _LEGACY_NEEDS_REVIEW):
        prior = None
    return classify_quality_status(
        validation,
        publication=publication,
        prior=prior,
    )