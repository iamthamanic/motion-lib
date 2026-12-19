#!/usr/bin/env python3
from pathlib import Path
from motionlib.release_manifest import build_release_manifest, write_release_manifest
import argparse

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--library", type=Path, default=Path("library"))
    args = p.parse_args()
    man = build_release_manifest(args.library)
    print(write_release_manifest(args.library, man))
if __name__ == "__main__":
    main()