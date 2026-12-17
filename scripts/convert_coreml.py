#!/usr/bin/env python3
"""Convert an ONNX pose model to CoreML (Apple Silicon). Requires coremltools."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    if len(sys.argv) != 3:
        print("Usage: convert_coreml.py in.onnx out.mlpackage", file=sys.stderr)
        sys.exit(2)
    from motionlib.adapters.coreml_adapter import convert_onnx_to_coreml

    src, dst = map(Path, sys.argv[1:])
    path = convert_onnx_to_coreml(src, dst)
    print(path)


if __name__ == "__main__":
    main()
