"""Production acceptance metrics and targets (MotionLib 1.0 quality gate)."""

from __future__ import annotations

from typing import Any

TARGETS = {
    "synthetic_3d_mpjpe_mm": 10.0,
    "real_mono_mpjpe_mm": 50.0,
    "real_multicam_mpjpe_mm": 25.0,
    "hand_object_contact_mm": 2.0,
    "unintended_penetration_mm": 1.0,
    "person_id_swaps": 0,
    "implausible_joint_jumps": 0,
}


def evaluate(report: dict[str, Any], measured: dict[str, float | int | None]) -> dict:
    """Compare measured metrics against targets. Missing keys → skipped."""
    rows = []
    passed = True
    for key, target in TARGETS.items():
        if key not in measured or measured[key] is None:
            rows.append(dict(metric=key, target=target, value=None, status="skipped"))
            continue
        value = measured[key]
        ok = value <= target
        if not ok:
            passed = False
        rows.append(dict(metric=key, target=target, value=value, status="pass" if ok else "fail"))
    # Always require blender-style package integrity when provided
    if report.get("package_valid") is False:
        passed = False
        rows.append(dict(metric="blender_export", target="pass", value="fail", status="fail"))
    return dict(passed=passed, checks=rows, targets=TARGETS)


def from_validation(quality: dict[str, Any]) -> dict[str, float | int | None]:
    """Map validation.json fields into acceptance measured dict."""
    contact_m = quality.get("contact_error_m")
    pen = quality.get("max_penetration_m")
    return {
        "implausible_joint_jumps": int(quality.get("jump_count") or len(quality.get("jump_frames") or [])),
        "hand_object_contact_mm": None if contact_m is None else float(contact_m) * 1000,
        "unintended_penetration_mm": None if pen is None else float(pen) * 1000,
        "person_id_swaps": quality.get("id_swaps"),
        "synthetic_3d_mpjpe_mm": quality.get("synthetic_3d_mpjpe_mm"),
        "real_mono_mpjpe_mm": quality.get("real_mono_mpjpe_mm"),
        "real_multicam_mpjpe_mm": quality.get("real_multicam_mpjpe_mm"),
    }
