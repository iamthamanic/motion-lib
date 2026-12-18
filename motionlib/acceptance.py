"""Production acceptance metrics and targets (MotionLib 1.0 quality gate).

Fail-closed: required metrics that are missing never PASS.
Statuses: PASS / FAIL / NOT_TESTED / NOT_APPLICABLE.
"""

from __future__ import annotations

from typing import Any

PASS = "PASS"
FAIL = "FAIL"
NOT_TESTED = "NOT_TESTED"
NOT_APPLICABLE = "NOT_APPLICABLE"

TARGETS = {
    "synthetic_3d_mpjpe_mm": 10.0,
    "real_mono_mpjpe_mm": 50.0,
    "real_multicam_mpjpe_mm": 25.0,
    "hand_object_contact_mm": 2.0,
    "unintended_penetration_mm": 1.0,
    "person_id_swaps": 0,
    "implausible_joint_jumps": 0,
}

# Must be measured (or explicitly NOT_APPLICABLE). Missing → FAIL.
REQUIRED_FOR_PRODUCTION = frozenset(
    {
        "implausible_joint_jumps",
        "hand_object_contact_mm",
        "unintended_penetration_mm",
        "person_id_swaps",
    }
)

# Need external ground truth; absent → NOT_TESTED (overall never PASS while present).
EXTERNAL_GT_METRICS = frozenset(
    {
        "synthetic_3d_mpjpe_mm",
        "real_mono_mpjpe_mm",
        "real_multicam_mpjpe_mm",
    }
)


def _normalize_status(raw: str | None) -> str | None:
    if raw is None:
        return None
    s = str(raw).strip().upper().replace("-", "_").replace(" ", "_")
    aliases = {
        "PASS": PASS,
        "FAIL": FAIL,
        "NOT_TESTED": NOT_TESTED,
        "NOT_APPLICABLE": NOT_APPLICABLE,
        "N_A": NOT_APPLICABLE,
        "NA": NOT_APPLICABLE,
        "SKIPPED": NOT_TESTED,
        "SKIP": NOT_TESTED,
        "PASS_": PASS,
        "FAIL_": FAIL,
    }
    return aliases.get(s)


def evaluate(
    report: dict[str, Any],
    measured: dict[str, float | int | None],
    *,
    applicability: dict[str, str] | None = None,
    require_external_gt: bool = False,
) -> dict:
    """Compare measured metrics against targets (fail-closed).

    Overall status rules:
    - Any FAIL → FAIL
    - Else any NOT_TESTED (including missing external GT) → NOT_TESTED
    - Else all PASS / NOT_APPLICABLE → PASS
    Missing required metrics without NOT_APPLICABLE → FAIL (never PASS).
    """
    applicability = {
        k: (_normalize_status(v) or str(v))
        for k, v in (applicability or {}).items()
    }
    for k, v in (report.get("applicability") or {}).items():
        applicability.setdefault(k, _normalize_status(v) or str(v))

    rows: list[dict[str, Any]] = []

    for key, target in TARGETS.items():
        app = _normalize_status(applicability.get(key))
        present = key in measured and measured[key] is not None
        value = measured.get(key) if present else None

        if app == NOT_APPLICABLE:
            rows.append(
                dict(metric=key, target=target, value=value, status=NOT_APPLICABLE)
            )
            continue

        if not present:
            if key in REQUIRED_FOR_PRODUCTION:
                rows.append(
                    dict(
                        metric=key,
                        target=target,
                        value=None,
                        status=FAIL,
                        reason="missing_required_metric",
                    )
                )
            else:
                status = FAIL if (require_external_gt and key in EXTERNAL_GT_METRICS) else NOT_TESTED
                rows.append(
                    dict(
                        metric=key,
                        target=target,
                        value=None,
                        status=status,
                        reason="external_ground_truth_absent"
                        if key in EXTERNAL_GT_METRICS
                        else "not_measured",
                    )
                )
            continue

        ok = float(value) <= float(target)
        rows.append(
            dict(
                metric=key,
                target=target,
                value=value,
                status=PASS if ok else FAIL,
            )
        )

    if report.get("package_valid") is False:
        rows.append(
            dict(metric="blender_export", target=PASS, value=FAIL, status=FAIL)
        )

    statuses = {r["status"] for r in rows}
    if FAIL in statuses:
        overall = FAIL
    elif NOT_TESTED in statuses:
        overall = NOT_TESTED
    else:
        overall = PASS

    return dict(
        passed=overall == PASS,
        status=overall,
        checks=rows,
        targets=TARGETS,
        statuses=[PASS, FAIL, NOT_TESTED, NOT_APPLICABLE],
    )


def from_validation(quality: dict[str, Any]) -> dict[str, float | int | None]:
    """Map validation.json fields into acceptance measured dict."""
    contact_m = quality.get("contact_error_m")
    pen = quality.get("max_penetration_m")
    measured: dict[str, float | int | None] = {
        "hand_object_contact_mm": None if contact_m is None else float(contact_m) * 1000,
        "unintended_penetration_mm": None if pen is None else float(pen) * 1000,
        "person_id_swaps": quality.get("id_swaps"),
        "synthetic_3d_mpjpe_mm": quality.get("synthetic_3d_mpjpe_mm"),
        "real_mono_mpjpe_mm": quality.get("real_mono_mpjpe_mm"),
        "real_multicam_mpjpe_mm": quality.get("real_multicam_mpjpe_mm"),
    }
    if "jump_count" in quality or quality.get("jump_frames") is not None:
        measured["implausible_joint_jumps"] = int(
            quality.get("jump_count")
            if quality.get("jump_count") is not None
            else len(quality.get("jump_frames") or [])
        )
    else:
        measured["implausible_joint_jumps"] = None
    return measured


def applicability_from_validation(quality: dict[str, Any]) -> dict[str, str]:
    """Read explicit non-measurable declarations from validation/quality."""
    out: dict[str, str] = {}
    raw = quality.get("applicability") or {}
    for k, v in raw.items():
        st = _normalize_status(v)
        if st == NOT_APPLICABLE:
            out[k] = NOT_APPLICABLE
        elif v is True or str(v).lower() in ("na", "n/a", "not_applicable"):
            out[k] = NOT_APPLICABLE
    for key in quality.get("non_measurable") or []:
        out[str(key)] = NOT_APPLICABLE
    return out
