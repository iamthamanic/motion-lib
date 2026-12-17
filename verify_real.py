"""Run additional real capture smoke tests in a private local directory."""

import json
import sys
from pathlib import Path

from motionlib.core import ingest
from motionlib.people import people
from real_benchmark import fetch

if __name__ == "__main__":
    if sys.argv[1:] != ["--download"]:
        raise SystemExit("Pass --download to retrieve NTU and OpenPose sample clips")
    base = Path.home() / ".motionlib" / "benchmark"
    base.mkdir(exist_ok=True, parents=True)
    ntu = fetch(
        base / "ntu.avi",
        "https://raw.githubusercontent.com/open-mmlab/mmaction2/a5a167dff2399e2d182a60332325f9c0d4663517/tools/data/skeleton/S001C001P001R001A001_rgb.avi",
        "92cea2b398b79fc619d545a042cd0bce8ace9aa4d482b8c1e30482311f204c4a",
    )
    street = fetch(
        base / "op.avi",
        "https://raw.githubusercontent.com/CMU-Perceptual-Computing-Lab/openpose/5c5d96523ef917bd30301245fdc8343937cae48d/examples/media/video.avi",
        "b73a09ea84c950383e0c354efcca019c33fdc0019850a12cdf00bc1ea827a30b",
    )
    print(json.dumps([ingest(ntu), *people(street, 2)], indent=2))
