"""Reproducible release manifest for catalog publishes (WP06)."""

from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .core import digest, read


def _git_head() -> str | None:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], stderr=subprocess.DEVNULL).decode().strip()
    except Exception:
        return None


def build_release_manifest(library_root: Path, *, asset_ids: list[str] | None = None, git_ref: str | None = None, workflow_run_id: str | None = None, import_finalize_report: Path | dict | None = None) -> dict[str, Any]:
    library_root = Path(library_root)
    fin = json.loads(Path(import_finalize_report).read_text()) if import_finalize_report and not isinstance(import_finalize_report, dict) else import_finalize_report
    asset_ids = asset_ids or [r["id"] for r in (fin or {}).get("published") or [] if r.get("id")]
    index_path = library_root / "index.json"
    entries = []
    for aid in asset_ids:
        folder = library_root / "assets" / aid
        if not folder.is_dir():
            continue
        man = read(folder / "manifest.json")
        entries.append({"id": aid, "title": man.get("title"), "license": man.get("license"), "motion_sha256": digest(folder / "motion.json"), "package_files_sha256": dict(man.get("files") or {}), "source_sha256": (man.get("source") or {}).get("sha256")})
    return {
        "schema": "motionlib.release_manifest/1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git_commit": git_ref or _git_head(),
        "workflow_run_id": workflow_run_id or os.environ.get("GITHUB_RUN_ID"),
        "library_index_sha256": digest(index_path) if index_path.is_file() else None,
        "asset_count": len(entries),
        "assets": entries,
        "import_finalize": {"report_path": (fin or {}).get("report_path"), "counts": (fin or {}).get("counts")},
    }


def write_release_manifest(library_root: Path, manifest: dict[str, Any], *, label: str | None = None) -> Path:
    reports = Path(library_root) / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    path = reports / f"release-manifest-{stamp}{f'-{label}' if label else ''}.json"
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf8")
    (reports / "release-manifest-latest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf8")
    return path