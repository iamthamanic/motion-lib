"""Batch ingest CLI orchestration: discover → fetch → full pipeline → report.

Purpose: configurable parallelism, resume, skip unchanged, cost controls.
Location: motionlib/batch_ingest.py
"""

from __future__ import annotations

import fcntl
import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from .core import digest
from .pipeline import process_source_file, write_import_report
from .sources import get_connector, list_sources
from .sources.base import SourceReport, sha256_file


def _state_path(cache_dir: Path, source: str) -> Path:
    return Path(cache_dir) / source / "_ingest_state.json"


def _load_state(path: Path) -> dict[str, Any]:
    path = Path(path)
    if not path.is_file():
        return {"done": {}, "failed": {}}
    with path.open("r", encoding="utf8") as f:
        fcntl.flock(f, fcntl.LOCK_SH)
        try:
            return json.loads(f.read() or "{}")
        except json.JSONDecodeError:
            return {"done": {}, "failed": {}}
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def _save_state(path: Path, state: dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(json.dumps({"done": {}, "failed": {}}, indent=2) + "\n", encoding="utf8")
    with path.open("r+", encoding="utf8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            raw = f.read()
            on_disk = json.loads(raw) if raw.strip() else {"done": {}, "failed": {}}
            for key in ("done", "failed"):
                state.setdefault(key, {})
                if isinstance(on_disk.get(key), dict):
                    state[key] = {**on_disk[key], **state[key]}
            f.seek(0)
            f.truncate()
            f.write(json.dumps(state, indent=2) + "\n")
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def _done_by_original_id(state: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Map source original_id → done row (avoids re-fetch on resume)."""
    out: dict[str, dict[str, Any]] = {}
    for checksum, meta in (state.get("done") or {}).items():
        if not isinstance(meta, dict):
            continue
        oid = meta.get("original_id")
        if not oid:
            continue
        row = {**meta, "sha256": checksum}
        out[str(oid)] = row
        # CMU stores cmu:subject::filename while discover yields cmu:filename stems.
        base = str(oid).split("::", 1)[0]
        out.setdefault(base, row)
    return out


def run_source(
    source: str,
    *,
    cache_dir: Path,
    dest_lib: Path | None = None,
    library_root: Path = Path("library"),
    max_files: int | None = None,
    workers: int = 1,
    resume: bool = True,
    skip_unchanged: bool = True,
    semantic: bool = False,
    dry_run: bool = False,
    connector_kwargs: dict | None = None,
) -> dict[str, Any]:
    cache_dir = Path(cache_dir)
    kwargs = dict(connector_kwargs or {})
    if max_files is not None and "max_files" not in kwargs:
        kwargs["max_files"] = max_files
    # Meshy budget fail-closed unless env or kwargs set
    if source == "meshy" and "budget_credits" not in kwargs:
        kwargs["budget_credits"] = int(os.getenv("MESHY_BUDGET_CREDITS", "0"))

    connector = get_connector(source, **kwargs)
    report = SourceReport(source=source)
    prep_notes: list[str] = []
    try:
        prep_notes = list(connector.prepare_cache(cache_dir) or [])
    except Exception as e:
        prep_notes = [f"prepare_cache failed: {e}"]
        report.notes.extend(prep_notes)
    state_file = _state_path(cache_dir, source)
    state = _load_state(state_file) if resume else {"done": {}, "failed": {}}
    library_root = Path(library_root)
    # Publishable packages land under library/assets (git catalog), not MOTIONLIB_HOME.
    if dest_lib is None:
        dest_lib = library_root / "_import_staging" / "assets"
    dest_lib = Path(dest_lib)
    dest_lib.mkdir(parents=True, exist_ok=True)

    if prep_notes:
        report.notes.extend(prep_notes)
    items = list(connector.discover(cache_dir))
    report.available = len(items)
    done_by_id = _done_by_original_id(state) if (resume and skip_unchanged) else {}
    if not items:
        report.blocked_reason = (
            f"No items discovered for {source}. "
            "Place lawful archives under cache or set API keys (see docs/LIBRARY_BOOTSTRAP.md)."
        )
        report.notes.append(report.blocked_reason)
        out = {
            **report.to_dict(),
            "secrets_needed": _secrets_needed(source),
        }
        return out

    def handle(item):
        if done_by_id:
            prior = done_by_id.get(item.original_id)
            if prior:
                return {
                    "status": "skipped_unchanged",
                    "id": item.original_id,
                    "sha256": prior.get("sha256"),
                    "existing": prior,
                }
        local = None
        try:
            fetched = connector.fetch(item, cache_dir)
            local = Path(fetched.local_path) if fetched.local_path else None
        except Exception as e:
            return {"status": "fetch_failed", "id": item.original_id, "error": str(e)}
        if local is None or not local.is_file():
            return {"status": "missing_file", "id": item.original_id}
        checksum = sha256_file(local)
        if skip_unchanged and checksum in state.get("done", {}):
            return {
                "status": "skipped_unchanged",
                "id": item.original_id,
                "sha256": checksum,
                "existing": state["done"][checksum],
            }
        if dry_run:
            return {"status": "dry_run", "id": item.original_id, "path": str(local)}
        prov = item.provenance(checksum=checksum)
        result = process_source_file(
            local,
            provenance=prov,
            features={
                "storypipe_hooks": True,
                "allow_quarantine_process": True,
                "skip_derived_interchange": os.getenv("MOTIONLIB_LEAN_IMPORT", "1") == "1",
            },
            dest_lib=dest_lib,
            library_index_root=library_root,
            semantic=semantic and bool(os.environ.get("OLLAMA_API_KEY")),
            skip_duplicates=True,
        )
        return {
            "status": "ok",
            "id": item.original_id,
            "sha256": checksum,
            "result": result,
        }

    if done_by_id and items:
        pending = [it for it in items if it.original_id not in done_by_id]
        skipped_n = len(items) - len(pending)
        if skipped_n:
            report.duplicates += skipped_n
            report.notes.append(f"resume: skipped {skipped_n} already ingested by original_id")
        items = pending

    state_lock = threading.Lock()

    def _slim_item_row(row: dict[str, Any]) -> dict[str, Any]:
        entry = {k: row[k] for k in ("status", "id", "sha256", "error") if k in row}
        res = row.get("result") or {}
        if isinstance(res, dict):
            entry["clips_identified"] = res.get("clips_identified")
            entry["processed_ids"] = [
                p.get("id") for p in (res.get("processed") or []) if p.get("id")
            ]
            entry["duplicates_count"] = len(res.get("duplicates") or [])
            entry["tech_failed_count"] = len(res.get("tech_failed") or [])
        if row.get("status") == "skipped_unchanged":
            entry["existing"] = row.get("existing")
        return entry

    def record_row(row: dict[str, Any]) -> None:
        report.items.append(_slim_item_row(row))
        st = row.get("status")
        if st == "ok":
            report.downloaded += 1
            r = row["result"]
            report.clips_identified += int(r.get("clips_identified") or 0)
            report.processed += len(r.get("processed") or [])
            report.duplicates += len(r.get("duplicates") or [])
            report.license_blocked += len(r.get("license_blocked") or [])
            report.tech_failed += len(r.get("tech_failed") or [])
            report.publishable += len(r.get("publishable") or [])
            report.quarantine += len(r.get("quarantine") or [])
            report.pending_visual_approval += len(r.get("publishable") or [])
            state.setdefault("done", {})[row["sha256"]] = {
                "original_id": row["id"],
                "assets": [p.get("id") for p in r.get("processed") or []],
            }
        elif st == "skipped_unchanged":
            report.duplicates += 1
        elif st in ("fetch_failed", "missing_file"):
            report.tech_failed += 1
            state.setdefault("failed", {})[row.get("id", "?")] = row.get("error") or st
        elif st == "dry_run":
            report.notes.append(f"dry_run {row['id']}")
        with state_lock:
            _save_state(state_file, state)

    if workers <= 1:
        for item in items:
            record_row(handle(item))
    else:
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = {ex.submit(handle, it): it for it in items}
            for fut in as_completed(futs):
                record_row(fut.result())
    out = {
        **report.to_dict(),
        "secrets_needed": _secrets_needed(source),
        "dry_run": dry_run,
    }
    return out


def _secrets_needed(source: str) -> list[str]:
    if source == "meshy":
        return ["MESHY_API_KEY", "MESHY_BUDGET_CREDITS"]
    if source in ("cmu", "100style", "quaternius", "accad", "kinemiq", "mixamo"):
        needed = []
        # semantic optional globally
        needed.append("OLLAMA_API_KEY (optional semantic)")
        return needed
    return ["OLLAMA_API_KEY (optional)"]


def run_all(
    sources: list[str] | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    sources = sources or list_sources()
    reports = {}
    for s in sources:
        reports[s] = run_source(s, **kwargs)
    summary = {
        "schema": "motionlib.import_report/1",
        "sources": reports,
        "totals": {
            k: sum(r.get(k, 0) or 0 for r in reports.values() if isinstance(r.get(k), int))
            for k in (
                "available",
                "downloaded",
                "clips_identified",
                "processed",
                "duplicates",
                "license_blocked",
                "tech_failed",
                "publishable",
                "quarantine",
            )
        },
    }
    return summary


def write_summary(summary: dict, out: Path) -> Path:
    return write_import_report(summary, out)
