#!/usr/bin/env python3
"""WP10: keep CMU/ACCAD imports running; run catalog pipeline when reports exist."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ML = ROOT / ".venv" / "bin" / "python"
LOG = ROOT / "library" / "reports" / "wp10-supervisor.log"
CMU_WORKERS = int(os.environ.get("WP10_CMU_WORKERS", "8"))
STUCK_HEARTBEATS = int(os.environ.get("WP10_STUCK_HEARTBEATS", "6"))  # ~12 min @ 120s


def utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def log(msg: str) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    line = f"{utc()} {msg}\n"
    LOG.open("a", encoding="utf8").write(line)
    print(line, end="")


def ingest_done(source: str) -> int:
    p = ROOT / "library" / "_inbox" / source / "_ingest_state.json"
    if not p.is_file():
        return 0
    for _ in range(5):
        try:
            return len(json.loads(p.read_text(encoding="utf8")).get("done") or {})
        except Exception:
            time.sleep(0.2)
    return -1


def proc_running(needle: str) -> bool:
    try:
        out = subprocess.check_output(["pgrep", "-f", needle], text=True)
        return bool(out.strip())
    except subprocess.CalledProcessError:
        return False


def proc_count(needle: str) -> int:
    try:
        out = subprocess.check_output(["pgrep", "-f", needle], text=True)
        return len([ln for ln in out.splitlines() if ln.strip()])
    except subprocess.CalledProcessError:
        return 0


def kill_cmu_importers() -> None:
    try:
        out = subprocess.check_output(["pgrep", "-f", "motionlib.cli import-source cmu"], text=True)
        for pid in out.split():
            subprocess.call(["kill", "-TERM", pid.strip()])
        time.sleep(5)
    except subprocess.CalledProcessError:
        pass


def spawn_import(source: str, workers: int, report: Path, log_name: str) -> None:
    env = os.environ.copy()
    env["MOTIONLIB_LEAN_IMPORT"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    cmd = [
        str(ML),
        "-m",
        "motionlib.cli",
        "import-source",
        source,
        "--cache",
        "library/_inbox",
        "--library",
        "library",
        "--workers",
        str(workers),
        "--report",
        str(report.relative_to(ROOT)),
    ]
    log_path = ROOT / "library" / "reports" / log_name
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf8") as lf:
        subprocess.Popen(
            cmd,
            cwd=ROOT,
            env=env,
            stdout=lf,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    log(f"spawned import-source {source} workers={workers} lean=1")


def run_pipeline() -> None:
    env = os.environ.copy()
    for rep, label in (
        (ROOT / "library/reports/import-accad-wp10-rerun.json", "accad"),
        (ROOT / "library/reports/import-cmu-wp10.json", "cmu"),
    ):
        log(f"import-finalize {label}")
        subprocess.check_call(
            [str(ML), "-m", "motionlib.cli", "import-finalize", "--library", "library", "--report", str(rep)],
            cwd=ROOT,
        )

    staging = ROOT / "library" / "_import_staging" / "assets"
    while staging.is_dir():
        ids = [p.name for p in staging.iterdir() if (p / "manifest.json").is_file()]
        if not ids:
            break
        batch = ids[:200]
        log(f"finalize staging batch size={len(batch)}")
        cmd = [str(ML), "-m", "motionlib.cli", "import-finalize", "--library", "library"]
        for aid in batch:
            cmd.extend(["--asset-id", aid])
        subprocess.check_call(cmd, cwd=ROOT)
        if len(ids) <= len(batch):
            break

    log("dedup-scan")
    dedup = ROOT / "library/reports/dedup-wp10.json"
    dedup.write_text(
        subprocess.check_output([str(ML), "-m", "motionlib.cli", "dedup-scan", "library"], cwd=ROOT, text=True),
        encoding="utf8",
    )
    log("catalog build")
    subprocess.check_call([str(ML), "-m", "motionlib.cli", "catalog", "build", "library"], cwd=ROOT)
    subprocess.check_call([str(ML), "-m", "unittest", "test_catalog_index_integrity", "-v"], cwd=ROOT)
    subprocess.check_call([str(ML), "scripts/wp10_summary.py"], cwd=ROOT)
    (ROOT / "library/reports/wp10-pipeline-complete.marker").write_text(utc() + "\n", encoding="utf8")
    log("pipeline complete")


def main() -> int:
    cmu_rep = ROOT / "library/reports/import-cmu-wp10.json"
    accad_rep = ROOT / "library/reports/import-accad-wp10-rerun.json"
    log(f"supervisor start PhaseC workers={CMU_WORKERS}")
    last_cmu = -1
    stagnant = 0
    while True:
        if not accad_rep.is_file():
            if not proc_running("import-source accad"):
                spawn_import("accad", 2, accad_rep, "import-accad-rerun.log")
        if not cmu_rep.is_file():
            n_cmu = proc_count("motionlib.cli import-source cmu")
            if n_cmu > 1:
                log(f"WARN multiple cmu importers ({n_cmu}); SIGTERM all")
                kill_cmu_importers()
                n_cmu = 0
            cur = ingest_done("cmu")
            if n_cmu > 0 and cur == last_cmu and cur >= 0:
                stagnant += 1
            else:
                stagnant = 0
            if n_cmu > 0 and stagnant >= STUCK_HEARTBEATS:
                log(f"STUCK cmu_done={cur} unchanged {stagnant} heartbeats; restart importer")
                kill_cmu_importers()
                stagnant = 0
                n_cmu = 0
            if n_cmu == 0:
                spawn_import("cmu", CMU_WORKERS, cmu_rep, "import-cmu.log")
            last_cmu = cur if cur >= 0 else last_cmu
        log(f"heartbeat cmu={ingest_done('cmu')}/2548 stagnant={stagnant}")
        if cmu_rep.is_file() and accad_rep.is_file():
            log("import reports ready")
            break
        time.sleep(120)

    run_pipeline()
    return 0


if __name__ == "__main__":
    sys.exit(main())