"""Full per-animation MotionLib pipeline for library bootstrap.

Purpose: source resolve → license → extract → normalize → store → semantic → dedup.
Location: motionlib/pipeline.py
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import uuid
from pathlib import Path
from typing import Any, Callable

import numpy as np

from .core import LIB, digest, ingest, read, save, validate, write_motion, file_digests
from .dedup import find_duplicate, motion_signature, scan_library
from .dedup_sqlite import DedupSqliteIndex
from .importers import extract_file
from .importers.bvh_native import points_to_motion
from .license_gate import Provenance, build_provenance, gate_for_publish
from .ollama_cloud import analyze_motion, apply_to_manifest

Progress = Callable[[float, str], None]

def _fit_timeline(points, fps: float, *, max_frames: int = 1801, target_fps: float = 30.0):
    """Downsample and/or split long mocap so write_motion constraints hold."""
    import numpy as np
    pts = np.asarray(points, dtype=float)
    fps = float(fps)
    # Downsample high FPS toward target_fps
    if fps > target_fps + 1e-6:
        step = max(1, int(round(fps / target_fps)))
        pts = pts[::step]
        fps = fps / step
    segments = []
    if len(pts) <= max_frames:
        segments.append((pts, fps, 0, len(pts)))
    else:
        # Non-overlapping chunks of max_frames
        start = 0
        while start < len(pts) - 1:
            end = min(start + max_frames, len(pts))
            chunk = pts[start:end]
            if len(chunk) >= 2:
                segments.append((chunk, fps, start, end))
            start = end
    return segments, fps




def _noop(p: float, msg: str = "") -> None:
    return None


def ingest_clip_points(
    *,
    title: str,
    points: np.ndarray,
    fps: float,
    provenance: Provenance,
    features: dict | None = None,
    dest_lib: Path | None = None,
    precomputed_motion: tuple[np.ndarray, np.ndarray, np.ndarray, dict] | None = None,
) -> dict[str, Any]:
    features = dict(features or {})
    lib = Path(dest_lib) if dest_lib else LIB
    lib.mkdir(parents=True, exist_ok=True)
    if precomputed_motion is not None:
        root, q, bone_offsets, import_meta = precomputed_motion
    else:
        root, q, bone_offsets, import_meta = points_to_motion(
            np.asarray(points, dtype=float), fps, return_meta=True
        )
    source = {
        "kind": provenance.extra.get("format") or "rig",
        "sha256": provenance.checksum,
        "engine": "motionlib-importer",
        "original_id": provenance.original_id,
        "dataset": provenance.source,
        "provenance": provenance.to_dict(),
    }
    with tempfile.TemporaryDirectory(dir=lib.parent) as t:
        path = Path(t) / uuid.uuid4().hex[:12]
        path.mkdir()
        write_motion(
            path, title, root, q, float(fps), source,
            tags=[provenance.source, provenance.license], features=features,
            offsets=bone_offsets,
            import_meta=import_meta,
        )
        m = read(path / "manifest.json")
        if features.get("skip_derived_interchange"):
            m["package"] = {**(m.get("package") or {}), "profile": "lean"}
        m["license"] = (
            provenance.license if provenance.publish_status != "quarantine" else "unreviewed"
        )
        m["credit"] = provenance.author or provenance.attribution
        m["provenance"] = provenance.to_dict()
        gate = gate_for_publish(provenance)
        m["publication"] = {
            "status": "quarantine" if gate["status"] == "quarantine" else "pending_review",
            "visibility": gate["status"],
            "allow_public": gate["allow_public"],
        }
        if features.get("storypipe_hooks"):
            from .storypipe import render_hook_manifest
            save(path / "storypipe-hook.json", render_hook_manifest(path=path))
        m["files"] = file_digests(path)
        save(path / "manifest.json", m)
        validate(path)
        final = lib / path.name
        if final.exists():
            shutil.rmtree(final)
        path.rename(final)
        m["id"] = final.name
        m["path"] = str(final)
        return m


def process_source_file(
    path: Path, *, provenance: Provenance, companion_asf: Path | None = None,
    features: dict | None = None, dest_lib: Path | None = None,
    library_index_root: Path | None = None, semantic: bool = True,
    skip_duplicates: bool = True, progress: Progress = _noop,
) -> dict[str, Any]:
    path = Path(path)
    features = dict(features or {})
    report: dict[str, Any] = {
        "file": str(path), "sha256": digest(path), "clips_identified": 0,
        "processed": [], "duplicates": [], "license_blocked": [],
        "tech_failed": [], "publishable": [], "quarantine": [],
    }
    gate = gate_for_publish(provenance)
    if gate["status"] == "quarantine" and not features.get("allow_quarantine_process"):
        report["license_blocked"].append({"reason": gate.get("reason"), "license": provenance.license})

    progress(0.05, "extract")
    ext = path.suffix.lower()
    if ext in {".mp4", ".mov", ".webm", ".mkv", ".avi"}:
        try:
            m = ingest(path, features)
            report["clips_identified"] = 1
            _post_process_asset(m, provenance, report, semantic=semantic,
                                library_index_root=library_index_root)
        except Exception as e:
            report["tech_failed"].append({"error": str(e)})
        return report

    extracted = extract_file(path, companion_asf=companion_asf)
    report["extract_warnings"] = extracted.warnings
    report["clips_identified"] = len(extracted.clips)
    if extracted.errors and not extracted.clips:
        report["tech_failed"].append({"errors": extracted.errors})
        return report

    dedup_index: DedupSqliteIndex | dict[str, Any] | None = None
    legacy_dedup = False
    root = library_index_root or Path("library")
    if skip_duplicates and root.exists():
        if os.environ.get("MOTIONLIB_DEDUP_LEGACY") == "1":
            dedup_index = scan_library(root)
            legacy_dedup = True
        else:
            dedup_index = DedupSqliteIndex.for_library(root)

    for i, clip in enumerate(extracted.clips):
        progress(0.1 + 0.8 * (i + 1) / max(len(extracted.clips), 1), clip.name)
        if clip.meta.get("video") or clip.points is None:
            if clip.points is None and not clip.meta.get("video"):
                report["tech_failed"].append({"clip": clip.name, "error": "no points"})
            continue
        try:
            root_arr, q, bone_offsets, import_meta = points_to_motion(
                np.asarray(clip.points), clip.fps, return_meta=True
            )
            motion_payload = {"root": root_arr.tolist(), "rotations": q.tolist()}
            if dedup_index and skip_duplicates:
                if legacy_dedup:
                    hit = find_duplicate(
                        source_sha256=report["sha256"] if len(extracted.clips) == 1 else None,
                        motion=motion_payload,
                        index=dedup_index,
                    )
                else:
                    hit = dedup_index.find_duplicate(
                        source_sha256=report["sha256"] if len(extracted.clips) == 1 else None,
                        motion=motion_payload,
                    )
                if hit:
                    report["duplicates"].append({
                        "clip": clip.name, "existing_id": hit["id"],
                        "match": hit.get("match", "sig"),
                    })
                    continue

            prov = build_provenance(
                source=provenance.source,
                original_id=f"{provenance.original_id}::{clip.name}",
                license=provenance.license, author=provenance.author,
                attribution=provenance.attribution, checksum=report["sha256"],
                format=clip.source_format, clip_name=clip.name,
            )
            title = f"{provenance.original_id} / {clip.name}".strip(" /")
            segments, _ = _fit_timeline(np.asarray(clip.points), clip.fps)
            for si, (seg_pts, seg_fps, a, b) in enumerate(segments):
                seg_prov = prov
                seg_title = title[:120]
                if len(segments) > 1:
                    seg_prov = build_provenance(
                        source=provenance.source,
                        original_id=f"{provenance.original_id}::{clip.name}::part{si+1}",
                        license=provenance.license, author=provenance.author,
                        attribution=provenance.attribution, checksum=report["sha256"],
                        format=clip.source_format, clip_name=clip.name,
                        segment=[a, b], segment_index=si,
                    )
                    seg_title = f"{title} part{si+1}"[:120]
                precomp = None
                if len(segments) == 1 and si == 0 and np.array_equal(seg_pts, clip.points):
                    precomp = (root_arr, q, bone_offsets, import_meta)
                m = ingest_clip_points(
                    title=seg_title,
                    points=seg_pts,
                    fps=seg_fps,
                    provenance=seg_prov,
                    features=features,
                    dest_lib=dest_lib,
                    precomputed_motion=precomp,
                )
                if (
                    dedup_index
                    and m.get("id")
                    and isinstance(dedup_index, DedupSqliteIndex)
                ):
                    pkg = read(Path(m.get("path") or (LIB / m["id"])) / "manifest.json")
                    mot = read(Path(m.get("path") or (LIB / m["id"])) / "motion.json")
                    dedup_index.register_asset(
                        asset_id=m["id"],
                        source_sha256=report["sha256"],
                        motion=mot,
                        manifest=pkg,
                    )
                _post_process_asset(m, seg_prov, report, semantic=semantic,
                                    library_index_root=library_index_root)
        except Exception as e:
            report["tech_failed"].append({"clip": clip.name, "error": str(e)})

    progress(1.0, "done")
    return report


def _post_process_asset(m: dict, provenance: Provenance, report: dict, *,
                        semantic: bool, library_index_root: Path | None) -> None:
    gate = gate_for_publish(provenance)
    entry = {"id": m["id"], "title": m.get("title"), "visibility": gate["status"]}
    report["processed"].append(entry)
    if gate["status"] == "quarantine":
        report["quarantine"].append(entry)
    elif gate["allow_public"]:
        report["publishable"].append(entry)
    else:
        report.setdefault("private", []).append(entry)

    if not semantic:
        return
    try:
        path = Path(m.get("path") or (LIB / m["id"]))
        man = read(path / "manifest.json")
        sem = analyze_motion(
            title=man.get("title") or "", tags=list(man.get("tags") or []),
            fps=float(man["fps"]), frames=int(man["frames"]),
            quality=man.get("quality"), source=man.get("source"),
        )
        man = apply_to_manifest(man, sem)
        man["files"] = file_digests(path)
        save(path / "manifest.json", man)
        validate(path)
    except Exception as e:
        report.setdefault("semantic_errors", []).append({"id": m.get("id"), "error": str(e)})


def write_import_report(report: dict, out: Path) -> Path:
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    return out
