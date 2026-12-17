#!/usr/bin/env python3
"""Probe Apple Silicon / ONNX / CoreML readiness for MotionLib."""

from __future__ import annotations

import json
import platform
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    report = {
        "platform": sys.platform,
        "machine": platform.machine(),
        "processor": platform.processor(),
        "python": sys.version,
        "mac_ver": platform.mac_ver(),
    }
    try:
        import onnxruntime as ort

        report["onnxruntime"] = ort.__version__
        report["ort_providers"] = ort.get_available_providers()
    except ImportError:
        report["onnxruntime"] = None
    try:
        import coremltools as ct

        report["coremltools"] = ct.__version__
    except ImportError:
        report["coremltools"] = None
    from motionlib.adapters import available_backends
    from motionlib.capture import HOME

    report["motionlib_home"] = str(HOME)
    report["backends"] = available_backends()
    report["models_dir"] = sorted(p.name for p in (HOME / "models").glob("*")) if (HOME / "models").exists() else []
    out = ROOT / "benchmarks" / "results" / "hw_probe.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf8")
    print(json.dumps(report, indent=2))
    print("wrote", out, file=sys.stderr)


if __name__ == "__main__":
    main()
