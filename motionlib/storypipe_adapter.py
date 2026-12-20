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


def retrieve_published_motion(
    motion_id: str,
    *,
    cache_library: Path,
    github_ref: str = "main",
    github_repo: str = "iamthamanic/motion-lib",
    local_mirror_root: Path | None = None,
    library_root: Path | None = None,
    version: str | None = None,
    require_quality: str | None = None,
) -> LoadedMotion:
    """Load from checkout; on miss fetch published GitHub asset then validate (WP13)."""
    use_remote = local_mirror_root is not None or github_ref != "main" or github_repo != "iamthamanic/motion-lib"
    if not use_remote:
        try:
            return load_motion(
                motion_id,
                version=version,
                library_root=library_root,
                require_quality=require_quality,
            )
        except StoryPipeAdapterError as exc:
            if exc.code != "MOTION_NOT_FOUND":
                raise
    from .github_catalog import GitHubCatalogError, fetch_published_asset

    cache_library = Path(cache_library)
    try:
        meta = fetch_published_asset(
            motion_id,
            cache_library,
            repo=github_repo,
            ref=github_ref,
            local_root=local_mirror_root,
        )
    except GitHubCatalogError as exc:
        raise StoryPipeAdapterError(exc.code, str(exc)) from exc
    loaded = load_motion(
        motion_id,
        version=version,
        library_root=cache_library,
        require_quality=require_quality,
    )
    loaded.manifest.setdefault("retrieval", {})
    loaded.manifest["retrieval"].update(
        {
            "source": "github",
            "ref": github_ref,
            "repo": github_repo,
            "idempotent_fetch": meta.get("idempotent"),
        }
    )
    return loaded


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


# WP12 production motion types (starter roles + combined transition proof).
WP12_MOTION_TYPES = (
    "walk",
    "sit",
    "stand_up",
    "wave",
    "point",
    "dialogue_gesture",
    "grasp",
    "motion_transitions",
)

WP12_ROLE_ALIAS = {
    "motion_transitions": "regression_transition",
    "stand-up": "stand_up",
    "standup": "stand_up",
    "dialogue": "dialogue_gesture",
}


def _normalize_wp12_role(role: str) -> str:
    key = role.strip().casefold().replace("-", "_").replace(" ", "_")
    return WP12_ROLE_ALIAS.get(key, key)


def _checkout_root(*, library_root: Path | None = None) -> Path:
    """Repo root for rig_profiles/ and library/ (works after ``pip install .`` from checkout)."""
    lib = Path(library_root) if library_root else Path("library")
    if lib.is_dir() and (lib.parent / "rig_profiles").is_dir():
        return lib.parent.resolve()
    cwd = Path.cwd()
    for base in (cwd, *cwd.parents):
        if (base / "pyproject.toml").is_file() and (base / "rig_profiles").is_dir():
            return base.resolve()
    return Path(__file__).resolve().parents[1]


def _bundled_storypipe_asset(name: str) -> Path:
    """Shipped in ``motionlib/data``; benchmarks/ paths for editable tree checkouts."""
    here = Path(__file__).resolve().parent
    legacy = {
        "katulu_pose_sets.json": here.parent / "benchmarks/wp12/katulu_pose_sets.json",
        "wave-katulu-map.json": here.parent / "benchmarks/wp05/wave-katulu-map.json",
    }
    for path in (here / "data" / name, legacy.get(name)):
        if path is not None and path.is_file():
            return path
    raise FileNotFoundError(f"StoryPipe asset missing: {name}")


def load_pose_sets(path: Path | None = None) -> dict[str, Any]:
    default = _bundled_storypipe_asset("katulu_pose_sets.json")
    return read(Path(path) if path else default)


def auto_mapping_from_motion(
    loaded: LoadedMotion,
    pose_names: list[str],
    *,
    joints: list[str] | None = None,
    fps: int = 24,
) -> dict[str, Any]:
    """Curate clip pose keys from frames along the motion (same motion id for each pose)."""
    if not pose_names:
        raise StoryPipeAdapterError("NO_POSES", "Mindestens eine Pose erforderlich")
    n = max(1, loaded.frames)
    if len(pose_names) == 1:
        frames = [0]
    else:
        frames = [0, n // 2, n - 1][: len(pose_names)]
        while len(frames) < len(pose_names):
            frames.append(min(n - 1, frames[-1] + 1))
    jid = loaded.motion_id
    return {
        "fps": int(fps),
        "joints": list(
            joints
            or [
                "LeftForeArm",
                "LeftHand",
                "RightForeArm",
                "RightHand",
                "LeftUpLeg",
                "RightUpLeg",
            ]
        ),
        "poses": {name: {"id": jid, "frame": int(f)} for name, f in zip(pose_names, frames, strict=False)},
    }


def discover_rig_profiles(rig_dir: Path | None = None) -> list[dict[str, Any]]:
    root = Path(rig_dir or _checkout_root() / "rig_profiles")
    rows: list[dict[str, Any]] = []
    for path in sorted(root.glob("*.json")):
        profile = read(path)
        profile.setdefault("name", path.stem)
        assess = assess_rig_profile(profile)
        rows.append(
            {
                "path": str(path.resolve()),
                "name": profile["name"],
                "compatible": assess["compatible"],
                "missing_joints": assess.get("missing_joints") or [],
                "root_scale_ok": assess.get("root_scale_ok"),
            }
        )
    return rows


def pick_compatible_rig_profile(
    profiles: list[Path] | list[dict[str, Any]],
    *,
    prefer: str | None = None,
) -> tuple[dict[str, Any], Path]:
    """Select first compatible rig profile; optional name preference."""
    loaded: list[tuple[dict[str, Any], Path]] = []
    for item in profiles:
        if isinstance(item, Path):
            prof = read(item)
            prof.setdefault("name", item.stem)
            loaded.append((prof, item))
        else:
            path = Path(item.get("path") or item.get("_path") or "")
            prof = dict(item)
            if "offsets" not in prof and path.is_file():
                prof = read(path)
                prof.setdefault("name", path.stem)
            loaded.append((prof, path))
    compatible = [(p, path) for p, path in loaded if assess_rig_profile(p)["compatible"]]
    if not compatible:
        raise StoryPipeAdapterError("NO_COMPATIBLE_RIG", "Kein kompatibles Rig-Profil gefunden")
    if prefer:
        for prof, path in compatible:
            if prof.get("name") == prefer:
                return prof, path
    return compatible[0]


def select_motion_for_role(
    role: str,
    *,
    library_root: Path | None = None,
    query: str | None = None,
    require_quality: str | None = None,
) -> dict[str, Any]:
    """Agent search→select: starter catalog pin, else catalog index search."""
    from .starter_catalog import ROLE_SEARCH, load_starter_entry

    norm = _normalize_wp12_role(role)
    starter_role = norm
    if norm == "motion_transitions":
        starter_role = "regression_transition"
    root = Path(library_root or "library")
    try:
        entry = load_starter_entry(starter_role, library_root=root)
        loaded = load_motion(
            entry["motion_id"],
            library_root=root,
            require_quality=require_quality,
        )
        return {
            "role": norm,
            "source": "starter_catalog",
            "search_query": query or norm,
            "starter_role": starter_role,
            "motion_id": loaded.motion_id,
            "version": loaded.version,
            "quality_status": loaded.quality_status,
            "description": entry.get("description"),
        }
    except (FileNotFoundError, ValueError):
        pass
    patterns = ROLE_SEARCH.get(starter_role) or ROLE_SEARCH.get(norm) or [norm]
    hits = search_motions(query or norm, index_path=root / "index.json")
    for row in hits:
        blob = f"{row.get('description') or ''} {' '.join(row.get('tags') or [])}".casefold()
        if not any(re.search(pat, blob, re.I) for pat in patterns):
            continue
        loaded = load_motion(
            row["id"],
            library_root=root,
            require_quality=require_quality,
        )
        return {
            "role": norm,
            "source": "index_search",
            "search_query": query or norm,
            "motion_id": loaded.motion_id,
            "version": loaded.version,
            "quality_status": loaded.quality_status,
            "description": row.get("description"),
        }
    raise StoryPipeAdapterError("MOTION_NOT_SELECTED", f"Keine Motion für Rolle {role!r}")


def _motion_kinematics_summary(retarget: dict[str, Any]) -> dict[str, Any]:
    import numpy as np

    pos = retarget.get("retarget", {}).get("positions") or []
    if not pos:
        return {"frames": 0}
    pts = np.array(pos, dtype=float)
    hip = pts[:, 0]
    wrist_l, wrist_r = pts[:, 7], pts[:, 11]
    return {
        "frames": int(pts.shape[0]),
        "hip_displacement_m": round(float(np.linalg.norm(hip[-1] - hip[0])), 5),
        "hip_y_range_m": round(float(hip[:, 1].max() - hip[:, 1].min()), 5),
        "wrist_span_mean_m": round(float(np.linalg.norm(wrist_l - wrist_r, axis=-1).mean()), 5),
    }


def _loaded_from_motion_dict(base: LoadedMotion, motion: dict[str, Any]) -> LoadedMotion:
    import shutil
    import tempfile

    from .core import file_digests

    tmp = Path(tempfile.mkdtemp(prefix="ml_sp_motion_"))
    shutil.copytree(base.path, tmp / base.motion_id, dirs_exist_ok=True)
    work = tmp / base.motion_id
    merged = dict(read(work / "motion.json"))
    merged.update(motion)
    save(work / "motion.json", merged)
    man = read(work / "manifest.json")
    man["frames"] = motion["frames"]
    man["fps"] = motion["fps"]
    man["files"] = file_digests(work)
    save(work / "manifest.json", man)
    return load_motion(base.motion_id, library_root=tmp)


def build_transition_motion(
    role_a: str,
    role_b: str,
    *,
    library_root: Path | None = None,
) -> tuple[LoadedMotion, dict[str, Any]]:
    """Concatenate two starter motions for transition proof (sit→stand-up, etc.)."""
    from .retarget import combine_motions

    sel_a = select_motion_for_role(role_a, library_root=library_root)
    sel_b = select_motion_for_role(role_b, library_root=library_root)
    la = load_motion(sel_a["motion_id"], library_root=library_root)
    lb = load_motion(sel_b["motion_id"], library_root=library_root)
    combo = combine_motions(
        read(la.path / "motion.json"),
        read(lb.path / "motion.json"),
    )
    combined = _loaded_from_motion_dict(la, combo)
    meta = {
        "segments": [
            {"role": _normalize_wp12_role(role_a), **sel_a},
            {"role": _normalize_wp12_role(role_b), **sel_b},
        ],
        "combined_frames": combo["frames"],
        "combined_fps": combo["fps"],
    }
    return combined, meta


def agent_shot_pipeline(
    role: str,
    *,
    actor: str,
    line_id: str,
    actor_instance: str,
    library_root: Path | None = None,
    rig_profile: dict[str, Any] | Path | None = None,
    pose_set_rig: str = "katulu_rig2",
    require_quality: str | None = None,
    mirror: bool = False,
    transition_pair: tuple[str, str] | None = None,
) -> dict[str, Any]:
    """Production agent path: search→select→retarget→clip shot event."""
    norm = _normalize_wp12_role(role)
    root = Path(library_root or "library")
    transition_meta: dict[str, Any] | None = None
    if norm == "motion_transitions":
        pair = transition_pair or ("sit", "stand_up")
        loaded, transition_meta = build_transition_motion(
            pair[0],
            pair[1],
            library_root=root,
        )
        selection = {
            "role": norm,
            "source": "combined",
            "motion_id": loaded.motion_id,
            "version": loaded.version,
            "quality_status": loaded.quality_status,
            "transition": transition_meta,
        }
    else:
        selection = select_motion_for_role(
            norm,
            library_root=root,
            require_quality=require_quality,
        )
        loaded = load_motion(selection["motion_id"], library_root=root)

    pose_cfg = load_pose_sets()
    rig_block = pose_cfg.get(pose_set_rig) or {}
    role_poses = (rig_block.get("roles") or {}).get(norm)
    if norm == "wave" and loaded.motion_id == "00000000000a":
        mapping = json.loads(_bundled_storypipe_asset("wave-katulu-map.json").read_text(encoding="utf8"))
    elif role_poses:
        mapping = auto_mapping_from_motion(
            loaded,
            list(role_poses["poses"]),
            joints=rig_block.get("default_joints"),
            fps=int(role_poses.get("fps") or 24),
        )
    else:
        mapping = auto_mapping_from_motion(loaded, ["neutral", "explain", "neutral"])

    if rig_profile is None:
        rig_root = _checkout_root(library_root=root)
        prof, prof_path = pick_compatible_rig_profile(
            [
                rig_root / "rig_profiles/small-rig.json",
                rig_root / "rig_profiles/tall-rig.json",
            ],
            prefer="small-rig",
        )
    elif isinstance(rig_profile, Path):
        prof = read(rig_profile)
        prof.setdefault("name", rig_profile.stem)
        prof_path = rig_profile
    else:
        prof = dict(rig_profile)
        prof_path = Path(prof.get("_path") or "")

    retarget_row = retarget_motion(loaded, prof, mirror=mirror)
    frag = build_clip_from_mapping(loaded, mapping, actor=actor, line=line_id, mirror=mirror)
    clip_ev = build_clip_event(frag, actor_instance=actor_instance, line_id=line_id)
    prov = motionlib_provenance(loaded, rig=pose_set_rig)
    prov["wp12_role"] = norm
    prov["selection"] = selection
    prov["fk_rig_profile"] = prof.get("name")
    prov["clip_pose_names"] = sorted({k["pose"] for k in clip_ev.get("keys") or []})
    return {
        "role": norm,
        "selection": selection,
        "mapping": mapping,
        "retarget": retarget_row,
        "kinematics": _motion_kinematics_summary(retarget_row),
        "clip_fragment": frag,
        "clip_event": clip_ev,
        "provenance": prov,
        "rig_profile_path": str(prof_path) if prof_path else None,
        "transition": transition_meta,
    }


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