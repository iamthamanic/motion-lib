"""Distinct library motion quality lifecycle statuses (WP03 / WP11 three tiers).

Lifecycle: IMPORTED → TECHNICALLY_VALIDATED → SERIES_CANDIDATE → PRODUCTION_READY,
or QUARANTINED / FAIL. Legacy ``PENDING_VISUAL_APPROVAL`` / ``needs_review`` map to
``SERIES_CANDIDATE`` (automated render path without simulated ``visual_approved``).

Do not conflate with acceptance PASS/FAIL/NOT_TESTED.
Location: motionlib/quality_status.py
"""

from __future__ import annotations

from typing import Any

IMPORTED = "IMPORTED"
TECHNICALLY_VALIDATED = "TECHNICALLY_VALIDATED"
SERIES_CANDIDATE = "SERIES_CANDIDATE"
PRODUCTION_READY = "PRODUCTION_READY"
PENDING_VISUAL_APPROVAL = "PENDING_VISUAL_APPROVAL"
QUARANTINED = "QUARANTINED"
FAIL = "FAIL"

ALL_STATUSES = frozenset(
    {
        IMPORTED,
        TECHNICALLY_VALIDATED,
        SERIES_CANDIDATE,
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
    norm = s.upper().replace("-", "_").replace(" ", "_")
    if s == _LEGACY_NEEDS_REVIEW or norm == PENDING_VISUAL_APPROVAL:
        return SERIES_CANDIDATE
    return norm


def technical_checks(validation: dict[str, Any]) -> dict[str, Any]:
    """Reproducible anatomical / package-local checks (no external GT)."""
    jumps = int(
        validation.get("jump_count")
        if validation.get("jump_count") is not None
        else len(validation.get("jump_frames") or [])
    )
    below = list(validation.get("below_floor") or [])
    fk_max = validation.get("fk_max_error_m")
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
    _ = prior
    pub = publication or {}
    if pub.get("visibility") == "quarantine" or pub.get("status") == "quarantine":
        return QUARANTINED

    tech = technical_checks(validation)
    if not tech["passed"]:
        return FAIL

    if acceptance_passed is True and visual_approved:
        return PRODUCTION_READY

    if acceptance_passed is True and not visual_approved:
        return SERIES_CANDIDATE

    if tech["passed"]:
        return TECHNICALLY_VALIDATED

    return IMPORTED


def is_production_selectable(status: str | None) -> bool:
    return _norm_legacy(status) == PRODUCTION_READY


def is_series_candidate_selectable(status: str | None) -> bool:
    return _norm_legacy(status) == SERIES_CANDIDATE


def is_development_selectable(status: str | None) -> bool:
    return _norm_legacy(status) == TECHNICALLY_VALIDATED


def usage_tier(status: str | None) -> str | None:
    s = _norm_legacy(status)
    if s in (TECHNICALLY_VALIDATED, SERIES_CANDIDATE, PRODUCTION_READY):
        return s
    return None


def map_validation_report_status(
    validation: dict[str, Any],
    *,
    publication: dict[str, Any] | None = None,
    source_engine: str | None = None,
) -> str:
    prior = _norm_legacy(validation.get("status"))
    if source_engine == "motionlib-importer" and prior in (
        None,
        IMPORTED,
        SERIES_CANDIDATE,
        PENDING_VISUAL_APPROVAL,
        _LEGACY_NEEDS_REVIEW,
    ):
        prior = None
    return classify_quality_status(
        validation,
        publication=publication,
        prior=prior,
    )