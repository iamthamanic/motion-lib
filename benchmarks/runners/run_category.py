#!/usr/bin/env python3
"""Run MotionLib ingest over videos in one benchmark category folder."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from motionlib.core import HOME, ingest  # noqa: E402
from motionlib.modes import MODES  # noqa: E402

VIDEO_EXT = {".mp4", ".mov", ".webm", ".mkv", ".avi"}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("category")
    p.add_argument("--mode", default="quality", choices=list(MODES))
    p.add_argument(
        "--dir",
        type=Path,
        default=None,
        help="Override category directory",
    )
    args = p.parse_args()
    folder = args.dir or (ROOT / "benchmarks" / "categories" / args.category)
    if not folder.is_dir():
        raise SystemExit(f"Missing category folder: {folder}")
    videos = sorted(f for f in folder.iterdir() if f.suffix.lower() in VIDEO_EXT)
    if not videos:
        print(
            json.dumps(
                {
                    "category": args.category,
                    "videos": 0,
                    "note": "No videos found — place licensed media in " + str(folder),
                },
                indent=2,
            )
        )
        return
    out = []
    for video in videos:
        m = ingest(video, {"mode": args.mode, "title": video.stem})
        out.append({"file": video.name, "id": m["id"], "quality": m["quality"]})
    dest = ROOT / "benchmarks" / "results" / f"{args.category}_{args.mode}.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, indent=2), encoding="utf8")
    print(json.dumps({"wrote": str(dest), "n": len(out), "home": str(HOME)}, indent=2))


if __name__ == "__main__":
    main()
