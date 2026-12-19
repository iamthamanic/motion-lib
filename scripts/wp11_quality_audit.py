#!/usr/bin/env python3
"""WP11: batch quality_status audit from real validation (no threshold changes).

Location: scripts/wp11_quality_audit.py
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from motionlib.catalog_quality import audit_library


def main() -> int:
    p = argparse.ArgumentParser(description="WP11 library quality audit")
    p.add_argument("library", type=Path, nargs="?", default=Path("library"))
    p.add_argument("--write", action="store_true", help="Update validation.json + manifest + index")
    p.add_argument("--no-index", action="store_true", help="Skip index rebuild")
    args = p.parse_args()
    report = audit_library(
        args.library,
        write=args.write,
        rebuild_index=not args.no_index,
    )
    print(json.dumps({k: v for k, v in report.items() if k != "assets"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())