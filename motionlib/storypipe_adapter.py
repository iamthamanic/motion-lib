"""Native StoryPipe integration for Motion-Lib (WP05).

Resolves versioned packages from the library, validates checksums and quality,
retargets to compatible rig profiles, and emits episode_plan v3 clip events
with inline keys (StoryPipe director 0.6+). Does not modify StoryPipe repos.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .core import read, save, search, validate
from .retarget import clip, mirror_motion, project, resample_motion
from .rig import N

ADAPTER_SCHEMA = "storypipe.motionlib.adapter/1"
_MOTION_ID = re.compile(r"^[a-f0-9]{12}$")


class StoryPipeAdapterError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass
class LoadedMotion:
    path: Path
    manifest: dict[str, Any]
    motion_id: str
    version: str
    package_sha256: str
    quality_status: str

    @property
    def fps(self) -> float:
        return float(self.manifest["fps"])

    @property
    def frames(self) -> int:
        return int(self.manifest["frames"])


def _library_roots(library_root: Path | None) -> list[Path]:
    roots: list[Path] = []
    if library_root is not None:
        roots.append(Path(library_root).resolve())
    for candidate in (Path("library"), Path("golden")):
        if candidate.is_dir():
            roots.append(candidate.resolve())
    return roots


def resolve_motion_path(motion_id: str, *, library_root: Path | None = None) -> Path:
    if not _MOTION_ID.fullmatch(motion_id):
        raise StoryPipeAdapterError("INVALID_ID", f"Ungültige Motion-ID: {motion_id!r}")
    for base in _library_roots(library_root):
        for sub in (base / "assets" / motion_id, base / motion_id):
            if (sub / "manifest.json").is_file():
                return sub
    raise StoryPipeAdapterError(
        "MOTION_NOT_FOUND",
        f"Motion {motion_id} nicht in library (root={library_root or 'default'})",
    )


def search_motions(query: str = "", *, index_path: Path | None = None) -> list[dict[str, Any]]:
    """Search catalog index or live library manifests."""
    if index_path and Path(index_path).is_file():
        idx = read(index_path)
        rows = idx.get("assets") or []
        words = query.casefold().split()
        out = []
        for row in rows:
            hay = (row.get("description") or "") + " " + " ".join(row.get("tags") or [])
            if words and not all(w in hay.casefold() for w in words):
                continue
            out.append(row)
        return out
    return [dict(m) for m in search(query)]


def load_motion(
    motion_id: str,
    *,
    version: str | None = None,
    library_root: Path | None = None,
    require_quality: str | None = None,
) -> LoadedMotion:
    path = resolve_motion_path(motion_id, library_root=library_root)
    try:
        validate(path)
    except ValueError as exc:
        raise StoryPipeAdapterError("CHECKSUM_FAIL", str(exc)) from exc
    manifest = read(path / "manifest.json")
    ver = str(manifest.get("version", "0.1"))
    if version is not None and ver != version:
        raise StoryPipeAdapterError(
            "VERSION_MISMATCH",
            f"Motion {motion_id}: angefordert {version}, Paket hat {ver}",
        )
    quality = (manifest.get("quality") or {}).get("status") or manifest.get("acceptance_status")
    if require_quality and quality != require_quality:
        raise StoryPipeAdapterError(
            "QUALITY_BLOCKED",
            f"Motion {motion_id}: quality={quality!r}, erforderlich {require_quality!r}",
        )
    if quality == "rejected":
        raise StoryPipeAdapterError("QUALITY_REJECTED", f"Motion {motion_id} ist rejected")
    blob = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
    import hashlib

    pkg_sha = hashlib.sha256(blob).hexdigest()
    return LoadedMotion(
        path=path,
        manifest=manifest,
        motion_id=motion_id,
        version=ver,
        package_sha256=pkg_sha,
        quality_status=str(quality or "needs_review"),
    )


def assess_rig_profile(profile: dict[str, Any]) -> dict[str, Any]:
    """Check MotionLib 20-joint FK compatibility; returns status + missing fields."""
    offsets = profile.get("offsets") or {}
    missing = [j for j in N if j not in offsets]
    scale = profile.get("root_scale")
    ok_scale = scale is not None and 0 < float(scale) < 100
    if missing or not ok_scale:
        return {
            "compatible": False,
            "missing_joints": missing,
            "root_scale_ok": ok_scale,
            "rig": profile.get("name") or "unnamed",
        }
    return {"compatible": True, "missing_joints": [], "root_scale_ok": True, "rig": profile.get("name") or "unnamed"}


def retarget_motion(
    loaded: LoadedMotion,
    profile: dict[str, Any],
    *,
    mirror: bool = False,
    time_adapt_fps: int | None = None,
    time_adapt_frames: int | None = None,
) -> dict[str, Any]:
    check = assess_rig_profile(profile)
    if not check["compatible"]:
        raise StoryPipeAdapterError(
            "INCOMPATIBLE_RIG",
            f"Profil {check['rig']}: fehlende Gelenke {check['missing_joints']}",
        )
    motion = read(loaded.path / "motion.json")
    if mirror:
        motion = mirror_motion(motion)
    if time_adapt_fps is not None:
        motion = resample_motion(motion, time_adapt_fps, target_frames=time_adapt_frames)
    projected = project(loaded.path, profile)
    return {
        "motion_id": loaded.motion_id,
        "version": loaded.version,
        "rig": check["rig"],
        "quality_status": loaded.quality_status,
        "package_sha256": loaded.package_sha256,
        "fps": motion.get("fps", loaded.fps),
        "frames": motion.get("frames", loaded.frames),
        "retarget": projected,
        "motion_json": motion,
        "mirrored": bool(mirror),
    }


def build_clip_from_mapping(
    loaded: LoadedMotion,
    mapping: dict[str, Any] | Path,
    actor: str,
    line: str,
    *,
    clip_name: str | None = None,
    mirror: bool = False,
    time_adapt_fps: int | None = None,
) -> dict[str, Any]:
    """Match motion to pose keys (StoryPipe clip channel) using a wave-map style file."""
    if not isinstance(mapping, dict):
        mapping = json.loads(Path(mapping).read_text(encoding="utf8"))
    path = loaded.path
    if mirror or time_adapt_fps:
        import shutil
        import tempfile

        motion = read(path / "motion.json")
        if mirror:
            motion = mirror_motion(motion)
        if time_adapt_fps:
            motion = resample_motion(motion, time_adapt_fps)
        tmp_dir = Path(tempfile.mkdtemp(prefix="ml_sp_clip_"))
        shutil.copytree(path, tmp_dir / path.name, dirs_exist_ok=True)
        work = tmp_dir / path.name
        save(work / "motion.json", motion)
        frag = clip(work, mapping, actor, line)
    else:
        frag = clip(path, mapping, actor, line)
    name = clip_name or f"motionlib_{loaded.motion_id}"
    old = frag["clips"].pop(next(iter(frag["clips"])))
    frag["clips"] = {name: old}
    for ev in frag["events"]:
        if ev.get("channel") == "clip":
            ev["value"] = name
            ev["action"] = name
    for act in frag["actions"]:
        act["id"] = name
    frag["motionlib"] = motionlib_provenance(loaded)
    return frag


def motionlib_provenance(loaded: LoadedMotion, *, rig: str | None = None) -> dict[str, Any]:
    return {
        "schema": ADAPTER_SCHEMA,
        "motion_id": loaded.motion_id,
        "version": loaded.version,
        "rig_profile": rig,
        "package_sha256": loaded.package_sha256,
        "quality_status": loaded.quality_status,
        "title": loaded.manifest.get("title"),
        "fps": loaded.fps,
        "frames": loaded.frames,
    }


def build_clip_event(
    clip_fragment: dict[str, Any],
    *,
    actor_instance: str,
    line_id: str,
    edge: str = "start",
    duration_frames: int | None = None,
) -> dict[str, Any]:
    """Turn clip() output into one episode_plan v3 shot event (inline keys)."""
    if "events" not in clip_fragment or not clip_fragment["events"]:
        raise StoryPipeAdapterError("NO_CLIP", "Fragment enthält kein clip-Event")
    ev = dict(clip_fragment["events"][0])
    clip_name = ev["value"]
    keys = clip_fragment["clips"][clip_name]["keys"]
    out = {
        "at": {"line_id": line_id, "edge": edge},
        "channel": "clip",
        "target": actor_instance,
        "value": clip_name,
        "keys": keys,
        "action": clip_name,
    }
    if duration_frames is not None:
        out["duration_frames"] = int(duration_frames)
    return out


def apply_to_benchmark_plan(
    base_plan: dict[str, Any],
    clip_event: dict[str, Any],
    *,
    shot_id: str,
    provenance: dict[str, Any],
) -> dict[str, Any]:
    """Inject Motion-Lib clip into the first matching shot (or by shot_id)."""
    plan = json.loads(json.dumps(base_plan))
    src = plan.setdefault("source", {})
    src["importer"] = "motionlib-wp05"
    src["motionlib"] = provenance
    plan.setdefault("notes", []).append(
        f"WP05 motionlib {provenance.get('motion_id')} v{provenance.get('version')} rig={provenance.get('rig_profile')}"
    )
    for block in plan.get("blocks", []):
        for shot in block.get("shots", []):
            if shot.get("id") != shot_id:
                continue
            events = shot.setdefault("events", [])
            # Remove prior motionlib clip on same target
            events = [
                e
                for e in events
                if not (e.get("channel") == "clip" and e.get("value", "").startswith("motionlib_"))
            ]
            events.append(clip_event)
            shot["events"] = events
            return plan
    raise StoryPipeAdapterError("SHOT_NOT_FOUND", f"Shot {shot_id} nicht im Plan")


def write_render_log(path: Path, entries: list[dict[str, Any]]) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = {"schema": f"{ADAPTER_SCHEMA}.render_log", "entries": entries}
    save(path, doc)
    return path


def run_storypipe(
    plan_path: Path,
    *,
    project_root: Path,
    command: str = "render",
    storypipe_src: Path | None = None,
    extra_env: dict[str, str] | None = None,
    timeout_s: int = 600,
) -> dict[str, Any]:
    """Invoke local StoryPipe CLI (sibling clone) against a project + plan."""
    plan_path = Path(plan_path).resolve()
    project_root = Path(project_root).resolve()
    sp_root = Path(storypipe_src or Path(__file__).resolve().parents[2] / "storypipe")
    env = dict(extra_env or {})
    src = sp_root / "src"
    if not (src / "storypipe").is_dir():
        raise StoryPipeAdapterError("STORYPIPE_MISSING", f"StoryPipe src nicht gefunden: {src}")
    env.setdefault("PYTHONPATH", str(src))
    py = sys.executable
    if "python3.12" in str(py) or sys.version_info >= (3, 12):
        pass
    else:
        for candidate in ("/opt/homebrew/bin/python3.12", "/usr/local/bin/python3.12"):
            if Path(candidate).is_file():
                py = candidate
                break
    cmd = [
        py,
        "-m",
        "storypipe.cli",
        command,
        str(plan_path),
        "--project",
        str(project_root),
    ]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        env={**dict(__import__("os").environ), **env},
        timeout=timeout_s,
        cwd=str(sp_root),
    )
    out_tail = (proc.stdout or "")[-4000:]
    err_tail = (proc.stderr or "")[-2000:]
    try:
        payload = json.loads(proc.stdout.strip().splitlines()[-1]) if proc.stdout else {}
    except (json.JSONDecodeError, IndexError):
        payload = {"raw_stdout": proc.stdout, "raw_stderr": proc.stderr}
    payload["_exit_code"] = proc.returncode
    payload["_cmd"] = cmd
    if proc.returncode != 0:
        payload["_stderr_tail"] = err_tail
        payload["_stdout_tail"] = out_tail
    return payload


def dual_rig_retarget_report(
    motion_id: str,
    profiles: list[Path],
    *,
    library_root: Path | None = None,
) -> dict[str, Any]:
    """Compare retargeted hip height and wrist span across rig profiles (≥2 rigs)."""
    loaded = load_motion(motion_id, library_root=library_root)
    rows = []
    for prof_path in profiles:
        profile = read(prof_path)
        profile.setdefault("name", prof_path.stem)
        row = retarget_motion(loaded, profile)
        pos = row["retarget"]["positions"]
        if not pos:
            raise StoryPipeAdapterError("RETARGET_EMPTY", motion_id)
        import numpy as np

        pts = np.array(pos)
        wrist_l, wrist_r = pts[0, 7], pts[0, 11]
        span = float(np.linalg.norm(wrist_l - wrist_r))
        hip_y = float(pts[0, 0, 1])
        rows.append(
            {
                "rig": profile["name"],
                "root_scale": profile.get("root_scale"),
                "wrist_span_m": round(span, 4),
                "hip_y_m": round(hip_y, 4),
                "frames": row["frames"],
                "motion_id": motion_id,
                "version": loaded.version,
            }
        )
    return {"motion_id": motion_id, "version": loaded.version, "rigs": rows}