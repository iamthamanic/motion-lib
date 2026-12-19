#!/usr/bin/env python3
"""WP08: smoke ingest on videos outside Trial_2 / sweep tuning sets."""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from motionlib.core import ingest  # noqa: E402
from motionlib.video_recognition import evaluate_video_recognition  # noqa: E402
from real_benchmark import fetch  # noqa: E402

OUT = ROOT / "benchmarks" / "results" / "wp08-independent-videos.json"

NTU_URL = (
    "https://raw.githubusercontent.com/open-mmlab/mmaction2/a5a167dff2399e2d182a60332325f9c0d4663517/"
    "tools/data/skeleton/S001C001P001R001A001_rgb.avi"
)
NTU_SHA = "92cea2b398b79fc619d545a042cd0bce8ace9aa4d482b8c1e30482311f204c4a"
STREET_URL = (
    "https://raw.githubusercontent.com/CMU-Perceptual-Computing-Lab/openpose/"
    "5c5d96523ef917bd30301245fdc8343937cae48d/examples/media/video.avi"
)
STREET_SHA = "b73a09ea84c950383e0c354efcca019c33fdc0019850a12cdf00bc1ea827a30b"


def _smoke(path: Path, *, fast: bool, label: str) -> dict:
    try:
        meta = ingest(path, {"fast": True} if fast else {})
        return dict(label=label, path=str(path), ok=True, id=meta.get("id"), fast=fast)
    except Exception as exc:
        return dict(label=label, path=str(path), ok=False, error=str(exc), fast=fast)


def main() -> int:
    base = Path.home() / ".motionlib" / "benchmark"
    base.mkdir(parents=True, exist_ok=True)
    wave = ROOT / "golden" / "wave-input.mp4"
    ntu = fetch(base / "ntu.avi", NTU_URL, NTU_SHA)
    street = fetch(base / "op.avi", STREET_URL, STREET_SHA)

    rows = []
    if wave.is_file():
        rows.append(_smoke(wave, fast=False, label="golden_wave_default"))
        rows.append(_smoke(wave, fast=True, label="golden_wave_fast"))
    rows.append(_smoke(ntu, fast=True, label="ntu_mmaction2_fast"))
    rows.append(_smoke(street, fast=True, label="openpose_street_fast"))

    rb = subprocess.run(
        [sys.executable, str(ROOT / "real_benchmark.py"), "--download"],
        capture_output=True,
        text=True,
        cwd=str(ROOT),
    )
    if rb.returncode == 0:
        try:
            real = json.loads(rb.stdout)
        except json.JSONDecodeError:
            real = dict(parse_error=True, stdout_tail=rb.stdout[-500:])
    else:
        real = dict(error=rb.stderr[-800:] if rb.stderr else "real_benchmark failed")

    gate = evaluate_video_recognition()
    payload = dict(
        generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        independent_smoke=rows,
        pose2sim_real_benchmark=real,
        video_recognition_gate=gate,
    )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2) + "\n")
    print(json.dumps({"written": str(OUT), "gate_status": gate["status"]}, indent=2))
    return 0 if all(r.get("ok") for r in rows) else 1


if __name__ == "__main__":
  raise SystemExit(main())