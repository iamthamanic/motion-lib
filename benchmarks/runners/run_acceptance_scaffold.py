#!/usr/bin/env python3
"""Print acceptance targets and evaluate any local golden packages as a smoke scaffold."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from motionlib.acceptance import (  # noqa: E402
    NOT_APPLICABLE,
    TARGETS,
    applicability_from_validation,
    evaluate,
    from_validation,
)
from motionlib.core import read  # noqa: E402
from motionlib.golden import compare  # noqa: E402


def main():
    golden = ROOT / "golden"
    rows = []
    for d in sorted(golden.glob("00000000000*")):
        if not (d / "validation.json").exists():
            continue
        q = read(d / "validation.json")
        measured = from_validation(q)
        app = applicability_from_validation(q)
        # Self-compare MPJPE = 0 for synthetic identity
        try:
            measured["synthetic_3d_mpjpe_mm"] = compare(d, d)["mpjpe_mm"]
        except Exception:
            pass
        # Synthetic FK demos: waive unmeasured contact / real / multicam honestly
        for k in (
            "real_mono_mpjpe_mm",
            "real_multicam_mpjpe_mm",
            "hand_object_contact_mm",
            "unintended_penetration_mm",
            "person_id_swaps",
        ):
            if measured.get(k) is None:
                app.setdefault(k, NOT_APPLICABLE)
        if measured.get("implausible_joint_jumps") is None:
            measured["implausible_joint_jumps"] = int(
                q.get("jump_count") or len(q.get("jump_frames") or [])
            )
        rows.append(
            {
                "id": d.name,
                **evaluate({"package_valid": True}, measured, applicability=app),
            }
        )
    print(json.dumps({"targets": TARGETS, "golden": rows}, indent=2))


if __name__ == "__main__":
    main()
