#!/usr/bin/env python3
"""Build library/starter-catalog.json and print a short summary (WP07)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from motionlib.starter_catalog import build_starter_catalog, run_starter_regression, write_starter_catalog


def main() -> int:
    p = argparse.ArgumentParser(description="WP07 starter catalog builder")
    p.add_argument("--library", type=Path, default=ROOT / "library")
    p.add_argument("--index", type=Path, default=None)
    p.add_argument("--out", type=Path, default=None)
    p.add_argument("--regression", action="store_true", help="Run harness after build")
    args = p.parse_args()
    meta = write_starter_catalog(args.library, out=args.out, index_path=args.index)
    doc = build_starter_catalog(args.library, index_path=args.index or args.library / "index.json")
    print(json.dumps({"build": meta, "roles": [e["role"] for e in doc["entries"]]}, indent=2))
    if args.regression:
        rep = run_starter_regression(doc, library_root=args.library)
        print(json.dumps({"regression": {k: rep[k] for k in ("passed", "failed", "count")}}, indent=2))
        return 0 if rep["failed"] == 0 else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())