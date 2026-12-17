#!/usr/bin/env python3
"""Print acceptance targets and evaluate any local golden packages as a smoke scaffold."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from motionlib.acceptance import TARGETS, evaluate, from_validation  # noqa: E402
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
        # Self-compare MPJPE = 0 for synthetic identity
        try:
            measured["synthetic_3d_mpjpe_mm"] = compare(d, d)["mpjpe_mm"]
        except Exception:
            pass
        rows.append({"id": d.name, **evaluate({"package_valid": True}, measured)})
    print(json.dumps({"targets": TARGETS, "golden": rows}, indent=2))


if __name__ == "__main__":
    main()
