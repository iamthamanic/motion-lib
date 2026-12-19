"""Video recognition production gate (WP08).

Full approval requires calibrated real-world mono MPJPE (see ``acceptance.TARGETS``).
Gated mono failure does **not** block motion-library ingest, catalog, or StoryPipe.
"""

from __future__ import annotations

from typing import Any

from .acceptance import FAIL, PASS, TARGETS

PARTIAL = "PARTIAL"

# Latest honest full-ingest Pose2Sim + RTMPose reference run (independent 2D GT).
_EVIDENCE_DEFAULT = "benchmarks/results/real-benchmark-2026-12-19-wp08-verify.json"
_MEASURED = dict(
    synthetic_3d_mpjpe_mm=6.60,
    real_mono_mpjpe_mm=53.80,
    real_multicam_mpjpe_mm=21.27,
)
_EVIDENCE = _EVIDENCE_DEFAULT
_NOTE = (
    "Real mono ≤50 mm not met with freely available tooling; thresholds unchanged. "
    "Multicam and synth targets met. Experimental knee/shoulder Z amplify "
    "defaults off until full benchmarked."
)


def measured_snapshot() -> dict[str, float]:
    """Return pinned WP08 measurement snapshot (mm)."""
    return dict(_MEASURED)


def evaluate_video_recognition(
    measured: dict[str, float] | None = None,
    *,
    evidence_path: str = _EVIDENCE,
) -> dict[str, Any]:
    """Overall video-recognition ship status: PASS / PARTIAL / FAIL.

    PASS — all external-GT metrics at or under targets.
    PARTIAL — ingest + multicam + synth OK; mono over target (library + StoryPipe OK).
    FAIL — multicam or synth over target, or missing required safety metrics.
    """
    m = measured if measured is not None else measured_snapshot()
    synth_ok = float(m["synthetic_3d_mpjpe_mm"]) <= TARGETS["synthetic_3d_mpjpe_mm"]
    mono_ok = float(m["real_mono_mpjpe_mm"]) <= TARGETS["real_mono_mpjpe_mm"]
    multi_ok = float(m["real_multicam_mpjpe_mm"]) <= TARGETS["real_multicam_mpjpe_mm"]

    if synth_ok and mono_ok and multi_ok:
        status = PASS
        library_unblocked = True
        storypipe_unblocked = True
        full_approval = True
    elif synth_ok and multi_ok and not mono_ok:
        status = PARTIAL
        library_unblocked = True
        storypipe_unblocked = True
        full_approval = False
    else:
        status = FAIL
        library_unblocked = synth_ok and multi_ok
        storypipe_unblocked = library_unblocked
        full_approval = False

    return dict(
        status=status,
        full_video_recognition_approval=full_approval,
        motion_library_ingest=PASS if library_unblocked else FAIL,
        storypipe_binding=PASS if storypipe_unblocked else FAIL,
        measured=dict(m),
        targets=dict(
            synthetic_3d_mpjpe_mm=TARGETS["synthetic_3d_mpjpe_mm"],
            real_mono_mpjpe_mm=TARGETS["real_mono_mpjpe_mm"],
            real_multicam_mpjpe_mm=TARGETS["real_multicam_mpjpe_mm"],
        ),
        checks=[
            dict(
                metric="synthetic_3d_mpjpe_mm",
                value=m["synthetic_3d_mpjpe_mm"],
                target=TARGETS["synthetic_3d_mpjpe_mm"],
                status=PASS if synth_ok else FAIL,
            ),
            dict(
                metric="real_mono_mpjpe_mm",
                value=m["real_mono_mpjpe_mm"],
                target=TARGETS["real_mono_mpjpe_mm"],
                status=PASS if mono_ok else FAIL,
            ),
            dict(
                metric="real_multicam_mpjpe_mm",
                value=m["real_multicam_mpjpe_mm"],
                target=TARGETS["real_multicam_mpjpe_mm"],
                status=PASS if multi_ok else FAIL,
            ),
        ],
        evidence_path=evidence_path,
        note=_NOTE,
    )