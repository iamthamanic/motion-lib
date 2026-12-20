import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import uuid
import zipfile
from pathlib import Path

import cv2
import numpy as np

from .capture import HOME, analyze
from .library_paths import local_library, resolve_motion_dir
from .rig import OFFSETS, N, P, bvh, fk, glb, solve

# Upload sandbox (~/.motionlib/library). Published catalog: repo library/assets/.
LIB = local_library()
VIDEO = {".mp4", ".mov", ".webm", ".mkv", ".avi"}
FORMATS = VIDEO | {".glb", ".fbx", ".bvh"}


def save(path, obj):
    raw = json.dumps(obj, allow_nan=False, ensure_ascii=False, separators=(",", ":"))
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as t:
        t.write(raw.encode())
    os.replace(t.name, path)


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


# Files that may appear in a package but must never be checksummed into manifest.files
# (manifest cannot include its own digest without a circular update).
MANIFEST_EXCLUDE = frozenset({"manifest.json"})

# Canonical package payloads (derived previews may be regenerated on demand).
CANONICAL_FILES = frozenset(
    {
        "motion.json",
        "hands.json",
        "face.json",
        "contacts.json",
        "reference.json",
        "validation.json",
        "observations.json",
        "storypipe-hook.json",
    }
)

# Derived interchange (rebuildable from motion.json + optional tracks).
DERIVED_FILES = frozenset({"motion.glb", "motion.bvh", "preview.mp4"})

# Community ZIP: numerical + quality payloads (no source video / private observations).
COMMUNITY_FILES = frozenset(
    {
        "motion.json",
        "motion.glb",
        "motion.bvh",
        "preview.mp4",
        "contacts.json",
        "validation.json",
        "hands.json",
        "face.json",
        "reference.json",
        "storypipe-hook.json",
    }
)

# Minimum set required for any valid package (backward compatible with 0.1).
REQUIRED_PACKAGE_FILES = frozenset(
    {
        "motion.json",
        "motion.glb",
        "motion.bvh",
        "validation.json",
        "contacts.json",
        "preview.mp4",
    }
)

# WP10-PERF: lean rig imports — derived interchange generated on demand.
LEAN_PACKAGE_FILES = frozenset(
    {
        "motion.json",
        "validation.json",
        "contacts.json",
    }
)


def file_digests(path: Path, *, exclude: set[str] | frozenset[str] | None = None) -> dict[str, str]:
    """SHA-256 digests for package files. Never includes manifest.json."""
    skip = set(exclude or ()) | set(MANIFEST_EXCLUDE)
    return {
        f.name: digest(f)
        for f in sorted(path.iterdir(), key=lambda p: p.name)
        if f.is_file() and f.name not in skip and not f.name.startswith(".")
    }


def get(key):
    if not re.fullmatch("[a-f0-9]{12}", key):
        raise ValueError("Unbekannte Motion")
    # Prefer core.LIB first so tests / sandbox uploads that patch LIB win over
    # the published catalog under library/assets/.
    local = LIB / key
    if (local / "manifest.json").is_file():
        return local
    return resolve_motion_dir(key)


def search(query=""):
    # LIB-scoped (same contract as main). Studio browse uses studio_items.list_items.
    for file in sorted(
        LIB.glob("*/manifest.json"), key=lambda p: p.stat().st_mtime, reverse=True
    ):
        m = read(file)
        if all(
            word in (m["title"] + " " + " ".join(m["tags"])).casefold()
            for word in query.casefold().split()
        ):
            yield m


def blender(src, dst):
    exe = (
        os.getenv("BLENDER")
        or shutil.which("blender")
        or "/Applications/Blender.app/Contents/MacOS/Blender"
    )
    r = subprocess.run(
        [
            exe,
            "-b",
            "--factory-startup",
            "--disable-autoexec",
            "--python-exit-code",
            "1",
            "-P",
            str(Path(__file__).with_name("convert.py")),
            "--",
            str(src.resolve()),
            str(dst.resolve()),
        ],
        capture_output=True,
        timeout=180,
    )
    if r.returncode or not dst.exists():
        raise ValueError("Blender: " + r.stdout.decode(errors="replace")[-600:])


def frames_video(path, points, fps, yaw=0):
    proc = subprocess.Popen(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "bgr24",
            "-s",
            "480x480",
            "-r",
            str(fps),
            "-i",
            "-",
            "-vcodec",
            "libx264",
            "-threads",
            "2",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(path),
        ],
        stdin=subprocess.PIPE,
    )
    x = points[:, :, 0] * np.cos(yaw) + points[:, :, 2] * np.sin(yaw)
    xy = np.stack([x, -points[:, :, 1]], axis=2)
    lo = xy.min((0, 1))
    hi = xy.max((0, 1))
    fit = 352 / max(1.95, float(np.max(hi - lo)))
    screen = np.rint(240 + (xy - (lo + hi) / 2) * fit).astype(int)
    try:
        for a in screen:
            im = np.full((480, 480, 3), (37, 29, 25), np.uint8)
            for i in range(0, 480, 40):
                cv2.line(im, (i, 0), (i, 480), (48, 41, 38))
                cv2.line(im, (0, i), (480, i), (48, 41, 38))
            for j, p in enumerate(P[1:], 1):
                col = (
                    (195, 228, 104)
                    if N[j].startswith("Left")
                    else (105, 161, 252)
                    if N[j].startswith("Right")
                    else (230, 229, 226)
                )
                cv2.line(
                    im, tuple(a[p]), tuple(a[j]), col, 13 if j < 4 else 9, cv2.LINE_AA
                )
                cv2.circle(im, tuple(a[j]), 5, col, -1, cv2.LINE_AA)
            cv2.circle(im, tuple(a[3]), 19, (230, 229, 226), -1, cv2.LINE_AA)
            proc.stdin.write(im.tobytes())
    finally:
        proc.stdin.close()
        proc.wait()
    if proc.returncode:
        raise ValueError("FFmpeg-Export fehlgeschlagen")


def tags_for(pts):
    tags = ["humanoid"]
    for j, side in [(7, "links"), (11, "rechts")]:
        if np.mean(pts[:, j, 1] > pts[:, 2, 1]) > 0.1:
            tags.append("Hand oben " + side)
    if np.ptp(pts[:, 0, 1]) > 0.19:
        tags.append("Höhenwechsel")
    if np.ptp(pts[:, 0, 0]) > 0.24:
        tags.append("seitwärts")
    if np.ptp(pts[:, 15, 1] - pts[:, 19, 1]) > 0.18:
        tags.append("Beinarbeit")
    if np.max(np.ptp(pts, axis=0)) < 0.055:
        tags.append("statisch")
    return tags


def write_motion(
    path,
    title,
    root,
    q,
    fps,
    source,
    tracks=None,
    tags=(),
    *,
    features=None,
    image_size=None,
    offsets=None,
    import_meta=None,
):
    if len(root) < 2 or len(root) > 1801 or not 1 <= fps <= 240:
        raise ValueError("Zeitachse ungültig")
    features = features or {}
    bone_offsets = OFFSETS if offsets is None else np.asarray(offsets, float)
    if bone_offsets.shape != OFFSETS.shape or not np.isfinite(bone_offsets).all():
        raise ValueError("Offsets ungültig")
    pts = fk(root, q, bone_offsets)
    n = len(root)
    missing = [i for i, f in enumerate(tracks or []) if "pose" not in f]
    low = [i for i, f in enumerate(tracks or []) if f["visibility"] < 0.6]

    from .contacts import foot_ground_contacts, scan_hand_object_contacts, summarize_contacts
    from .quality import audit
    from .stabilize import count_jumps

    contacts = foot_ground_contacts(pts, fps)
    source = dict(source)
    if (
        features.get("foot_ground_ik")
        and not features.get("planar")
        and not features.get("fast")
    ):
        from .ik import correct_foot_ground

        root, q, foot_meta = correct_foot_ground(
            root, q, contacts, fps, bone_offsets
        )
        pts = fk(root, q, bone_offsets)
        contacts = foot_ground_contacts(pts, fps)
        source["foot_ground_ik"] = foot_meta
    hands_data = None
    if features.get("fingers") or features.get("hands"):
        from .hands import build_hands_track

        hands_data = build_hands_track(tracks or [], pts, image_size=image_size)
        save(path / "hands.json", hands_data)
    if features.get("face") and tracks:
        from .retarget import face_retarget

        face_frames = []
        for fr in tracks:
            if fr.get("face"):
                face_frames.append(face_retarget(fr["face"]))
            else:
                face_frames.append({})
        if any(face_frames):
            save(
                path / "face.json",
                dict(
                    version="0.4",
                    frames=face_frames,
                    note="MediaPipe blendshapes; map names to target morphs via retarget.face_retarget(mapping=…).",
                ),
            )
    if features.get("contacts_3d"):
        hw_frames = (hands_data or {}).get("frames")
        contacts.extend(
            scan_hand_object_contacts(
                pts, tracks or [], hw_frames, image_size=image_size or (640, 480)
            )
        )
    else:
        from .quality import image_contacts

        contacts.extend(image_contacts(tracks))

    # Production IK contact correction
    if features.get("ik_correct") and any(c.get("type") == "contact_3d" for c in contacts):
        from .ik import correct_contacts

        q, ik_meta = correct_contacts(root, q, contacts, pts)
        pts = fk(root, q, bone_offsets)
        source = dict(source)
        source["ik"] = ik_meta

    save(path / "contacts.json", contacts)
    if tracks:
        save(path / "observations.json", tracks)
        from .asset import write_reference

        write_reference(path, tracks, fps=fps, image_size=image_size)
    motion = dict(
        version="0.1",
        names=N,
        parents=P,
        offsets=np.asarray(bone_offsets).round(7).tolist(),
        fps=fps,
        root=np.asarray(root).round(7).tolist(),
        rotations=np.asarray(q).round(7).tolist(),
    )
    save(path / "motion.json", motion)
    if not features.get("skip_derived_interchange"):
        glb(path / "motion.glb", root, q, fps)
        bvh(path / "motion.bvh", root, q, fps)
        frames_video(path / "preview.mp4", pts, fps)
    jump_n = count_jumps(pts, fps)
    contact_stats = summarize_contacts(contacts)
    from .contacts import summarize_foot_ground
    from .quality_status import map_validation_report_status

    # Feature: foot-ground metrics for Studio / reprocess-feet; main: catalog quality map.
    foot_stats = summarize_foot_ground(pts, contacts, fps)
    anatomical = audit(pts, fps, tracks)
    report = dict(
        **anatomical,
        missing=missing,
        low_visibility=low,
        peak_joint_step_m=float(np.linalg.norm(np.diff(pts, axis=0), axis=2).max()),
        coverage=1 - len(missing) / n,
        jump_count=jump_n,
        root_z_range_m=float(np.ptp(np.asarray(root)[:, 2])),
        **foot_stats,
        **{k: v for k, v in contact_stats.items() if v is not None},
    )
    if import_meta:
        report["import"] = dict(import_meta)
        if import_meta.get("fk_max_error_m") is not None:
            report["fk_max_error_m"] = import_meta["fk_max_error_m"]
        if import_meta.get("fk_mean_error_m") is not None:
            report["fk_mean_error_m"] = import_meta["fk_mean_error_m"]
    engine = (source or {}).get("engine")
    if engine == "motionlib-importer" or (source or {}).get("kind") in ("bvh", "fbx", "rig", "c3d", "amc"):
        report.setdefault(
            "non_measurable",
            [
                "hand_object_contact_mm",
                "unintended_penetration_mm",
                "person_id_swaps",
                "synthetic_3d_mpjpe_mm",
                "real_mono_mpjpe_mm",
                "real_multicam_mpjpe_mm",
            ],
        )
    report["status"] = map_validation_report_status(
        report,
        source_engine=engine,
    )
    save(path / "validation.json", report)
    m = dict(
        id=path.name,
        title=title,
        tags=list(dict.fromkeys([*tags, *tags_for(pts)])),
        source=source,
        version="0.1",
        fps=fps,
        frames=n,
        quality=report,
        license="unreviewed",
        # manifest.json must never appear in files digests (circular checksum).
        files=file_digests(path),
    )
    if features.get("skip_derived_interchange"):
        m["package"] = {**(m.get("package") or {}), "profile": "lean"}
    if features.get("mode"):
        m["mode"] = features["mode"]
    save(path / "manifest.json", m)
    validate(path)
    return m


def validate(path):
    m = read(path / "manifest.json")
    if "manifest.json" in m.get("files", {}):
        raise ValueError("manifest.json darf keine eigene Prüfsumme enthalten")
    top_files = {k for k in m["files"] if "/" not in k}
    profile = (m.get("package") or {}).get("profile") or "full"
    required = LEAN_PACKAGE_FILES if profile == "lean" else REQUIRED_PACKAGE_FILES
    if not required <= top_files:
        raise ValueError("Paket unvollständig")
    for k, h in m["files"].items():
        if k == "manifest.json":
            raise ValueError("Prüfsumme falsch " + k)
        if "/" in k:
            # Only keyframes/<name> nested paths are allowed in packages.
            if not k.startswith("keyframes/") or ".." in k or k.count("/") != 1:
                raise ValueError("Prüfsumme falsch " + k)
            fp = path / k
        else:
            if Path(k).name != k:
                raise ValueError("Prüfsumme falsch " + k)
            fp = path / k
        if not fp.is_file() or digest(fp) != h:
            raise ValueError("Prüfsumme falsch " + k)
    a = read(path / "motion.json")
    q = np.array(a["rotations"])
    root = np.array(a["root"])
    offsets = np.array(a["offsets"], float)
    n = m["frames"]
    # FORMAT: fixed hierarchy; offsets may be subject-calibrated (multiview).
    if (
        a["names"] != N
        or a["parents"] != P
        or offsets.shape != OFFSETS.shape
        or not np.isfinite(offsets).all()
        or not np.allclose(offsets[0], 0, atol=1e-6)
        or a["version"] != "0.1"
        or not 1 <= a["fps"] == m["fps"] <= 240
        or n < 2
        or root.shape != (n, 3)
        or q.shape != (n, len(N), 4)
        or not np.isfinite(root).all()
        or not np.allclose(np.linalg.norm(q, axis=2), 1, atol=0.0001)
    ):
        raise ValueError("Rig oder Keyframes ungültig")
    return m["quality"]


def ingest(src, features=None, progress=lambda _: None):
    from .modes import resolve_mode

    features = dict(features or {})
    mode = resolve_mode(features.get("mode"), features)
    for k, v in mode.features().items():
        features.setdefault(k, v)
    ext = src.suffix.lower()
    if ext not in FORMATS or src.stat().st_size > 256 * 1024**2:
        raise ValueError("Format oder Größe ungültig")
    LIB.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=LIB.parent) as t:
        path = Path(t) / uuid.uuid4().hex[:12]
        path.mkdir()
        source = dict(kind=ext[1:], sha256=digest(src), mode=mode.name)
        image_size = None
        if ext in VIDEO:
            if features.get("anime_detect"):
                from .anime import detect_anime_style

                features["anime_hint"] = detect_anime_style(src)
            analyzed = analyze(src, features, progress)
            if len(analyzed) == 5:
                root, q, fps, tracks, bone_offsets = analyzed
            else:
                root, q, fps, tracks = analyzed
                bone_offsets = None
            estimator = (
                "2D"
                if features.get("planar")
                else "Full"
                if features.get("fast") or mode.name == "fast"
                else f"{features.get('backend', 'spatial')} + depth + stabilize"
            )
            source.update(
                engine="mediapipe-0.10.21",
                features={
                    k: v
                    for k, v in features.items()
                    if k not in ("title",) and not callable(v)
                },
                estimator=estimator,
            )
            shutil.copyfile(src, path / ("source" + ext))
            # Probe resolution for hand/object mapping
            import cv2

            cap = cv2.VideoCapture(str(src))
            image_size = (
                int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
                int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
            )
            cap.release()
        else:
            out = Path(t) / "points.json"
            blender(src, out)
            d = read(out)
            pts = np.array(d["points"])
            root = pts[:, 0]
            q = solve(pts)
            fps = d["fps"]
            tracks = None
            bone_offsets = None
            source.update(engine="blender")
        progress(0.94)
        m = write_motion(
            path,
            features.get("title") or src.stem,
            root,
            q,
            fps,
            source,
            tracks,
            features=features,
            image_size=image_size,
            offsets=bone_offsets,
        )
        if features.get("storypipe_hooks"):
            from .storypipe import render_hook_manifest

            save(path / "storypipe-hook.json", render_hook_manifest(path=path))
            m = read(path / "manifest.json")
            # Re-hash payloads only — never include manifest.json itself.
            m["files"] = file_digests(path)
            save(path / "manifest.json", m)
            validate(path)
        path.rename(LIB / path.name)
        return m


def story(key, actor, line, value, channel="pose"):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}", line) or (
        channel == "hand" and not re.fullmatch(r"(left|right|both):.+", value)
    ):
        raise ValueError("Line-ID oder Handwert ungültig")
    # Align with StoryPipe episode_plan.v3 event channels (subset used by MotionLib story()).
    if channel not in ["pose", "body", "hand", "clip", "expression"] or not all(
        [actor, line, value]
    ):
        raise ValueError("Zuordnung fehlt")
    m = read(get(key) / "manifest.json")
    return dict(
        actions=[
            dict(
                id="ml_" + key,
                kind="pose" if channel == "pose" else "movement",
                text=m["title"],
                required=True,
            )
        ],
        events=[
            dict(
                at=dict(line_id=line, edge="start"),
                channel=channel,
                target=actor,
                value=value,
                action="ml_" + key,
            )
        ],
    )


def pack(key, dest, lic=None, credit=""):
    """Export package ZIP. Community packs exclude source video and observations."""
    path = get(key)
    validate(path)
    m = read(path / "manifest.json")
    if lic and (lic not in ("CC0-1.0", "CC-BY-4.0") or not credit.strip()):
        raise ValueError("Lizenz und Urheber erforderlich")
    allowed = set(COMMUNITY_FILES)
    if not lic:
        allowed = allowed | {"observations.json"}
    files = {
        k: v
        for k, v in m["files"].items()
        if k in allowed and (path / k).is_file() and k != "manifest.json"
    }
    # Ensure every community-relevant present file is listed with a fresh digest
    for name in sorted(allowed):
        fp = path / name
        if fp.is_file() and name not in files:
            files[name] = digest(fp)
    m = dict(m)
    m["files"] = files
    if lic:
        m.update(
            license=lic,
            credit=credit,
            source={"kind": "community", "review": "pending"},
        )
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps(m, ensure_ascii=False, indent=2))
        for k in files:
            z.write(path / k, k)
