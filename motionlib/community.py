"""Public catalog validation. Canonical movement data is accepted and preserved."""

import hashlib
import json
import re
import tempfile
import zipfile
from pathlib import Path

import numpy as np

from .core import COMMUNITY_FILES, LIB, file_digests, save
from .rig import OFFSETS, N, P, bvh, fk, glb

# Optional canonical extras preserved on roundtrip when present.
OPTIONAL_CANONICAL = frozenset(
    {
        "hands.json",
        "face.json",
        "reference.json",
        "storypipe-hook.json",
    }
)


def check(file):
    with zipfile.ZipFile(file) as z:
        names = set(z.namelist())
        if any("/" in n or n.startswith(".") for n in names):
            raise ValueError("Community-Paket ungültig")
        if "manifest.json" not in names or "motion.json" not in names:
            raise ValueError("Community-Paket ungültig")
        # Backward compatible: exact legacy set OR subset of COMMUNITY_FILES + manifest
        allowed = {"manifest.json"} | set(COMMUNITY_FILES)
        if not names <= allowed:
            raise ValueError("Community-Paket ungültig")
        if sum(f.file_size for f in z.infolist()) > 48 * 1024**2:
            raise ValueError("Community-Paket ungültig")
        # Require core numerical + quality files
        core_need = {
            "motion.json",
            "validation.json",
            "contacts.json",
        }
        if not core_need <= names:
            raise ValueError("Community-Paket ungültig")
        m = json.loads(z.read("manifest.json"))
        if "manifest.json" in m.get("files", {}):
            raise ValueError("manifest.json darf keine eigene Prüfsumme enthalten")
        if (
            m["license"] not in ["CC0-1.0", "CC-BY-4.0"]
            or not m["credit"].strip()
            or not re.fullmatch("[0-9a-f]{12}", m["id"])
        ):
            raise ValueError("Lizenz oder ID fehlt")
        if (
            not isinstance(m["title"], str)
            or not isinstance(m["tags"], list)
            or not all(isinstance(t, str) for t in m["tags"])
        ):
            raise ValueError("Metadaten")
        for k, expected in m["files"].items():
            if k == "manifest.json":
                raise ValueError("Beschädigte Datei " + k)
            if k not in names:
                raise ValueError("Beschädigte Datei " + k)
            if hashlib.sha256(z.read(k)).hexdigest() != expected:
                raise ValueError("Beschädigte Datei " + k)
        a = json.loads(z.read("motion.json"))
        n = m["frames"]
        if (
            a["version"] != "0.1"
            or a["names"] != N
            or a["parents"] != P
            or a["offsets"] != OFFSETS.tolist()
            or not 2 <= n <= 1801
            or not 1 <= a["fps"] <= 240
        ):
            raise ValueError("Rig")
        q = np.asarray(a["rotations"], float)
        root = np.asarray(a["root"], float)
        if (
            q.shape != (n, len(N), 4)
            or root.shape != (n, 3)
            or not np.all(np.abs(root) < 100)
            or not np.allclose(np.linalg.norm(q, axis=2), 1, atol=0.0001)
        ):
            raise ValueError("Daten ungültig")
        extras = {
            name: json.loads(z.read(name))
            for name in OPTIONAL_CANONICAL
            if name in names
        }
        contacts = json.loads(z.read("contacts.json"))
        validation = json.loads(z.read("validation.json"))
        return m, root, q, a["fps"], extras, contacts, validation, names


def _rebuild_derived(path: Path, root, q, fps):
    """Regenerate GLB/BVH/preview from canonical motion (lossy media OK to rebuild)."""
    pts = fk(root, q)
    glb(path / "motion.glb", root, q, fps)
    bvh(path / "motion.bvh", root, q, fps)
    from .core import frames_video

    frames_video(path / "preview.mp4", pts, fps)


def install(file):
    """Import community ZIP preserving all canonical numerical payloads."""
    m, root, q, fps, extras, contacts, validation, names = check(file)
    LIB.mkdir(parents=True, exist_ok=True)
    dest = LIB / m["id"]
    if dest.exists():
        raise ValueError("ID bereits vorhanden")
    with tempfile.TemporaryDirectory(dir=LIB.parent) as tmp:
        p = Path(tmp) / m["id"]
        p.mkdir()
        # Preserve motion.json bytes for lossless numerical roundtrip
        with zipfile.ZipFile(file) as z:
            motion_raw = z.read("motion.json")
            (p / "motion.json").write_bytes(motion_raw)
            for name in OPTIONAL_CANONICAL:
                if name in names:
                    (p / name).write_bytes(z.read(name))
            (p / "contacts.json").write_bytes(z.read("contacts.json"))
            (p / "validation.json").write_bytes(z.read("validation.json"))
        _rebuild_derived(p, root, q, fps)
        item = dict(
            id=m["id"],
            title=m["title"],
            tags=list(m["tags"]),
            source=dict(kind="community", from_zip=True),
            version=m.get("version", "0.1"),
            fps=fps,
            frames=m["frames"],
            quality=validation if isinstance(validation, dict) else dict(status="needs_review"),
            license=m["license"],
            credit=m["credit"],
            files=file_digests(p),
        )
        if m.get("mode"):
            item["mode"] = m["mode"]
        save(p / "manifest.json", item)
        from .core import validate

        validate(p)
        p.rename(dest)
    return item


def index(base):
    entries = []
    for file in sorted(Path(base).glob("*.zip")):
        m, *_ = check(file)
        if file.stem != m["id"]:
            raise ValueError("Dateiname muss ID sein")
        entries.append(
            {
                k: m[k]
                for k in ("id", "title", "tags", "credit", "license", "frames", "fps")
                if k in m
            }
        )
    return entries


def write_catalog(base, out=None):
    """Write community/index.json style catalog for a folder of validated ZIPs."""
    entries = index(Path(base))
    dest = Path(out) if out else Path(base) / "index.json"
    dest.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf8")
    return {"path": str(dest), "count": len(entries), "entries": entries}


def workflow_checklist():
    """Community Library contribution steps."""
    return [
        "Validate locally: motionlib validate ID",
        "Export community ZIP: motionlib community ID out.zip --license … --credit … --rights-confirmed",
        "Review title/tags for private data",
        "Place ZIP as <id>.zip in a catalog folder",
        "motionlib index folder > community/index.json",
        "Open a pull request per CONTRIBUTING.md — do not commit source video",
    ]


def roundtrip_canonical_keys():
    """Keys that must survive community export → install (numerical fidelity)."""
    return sorted(
        {"motion.json", "contacts.json", "validation.json"} | OPTIONAL_CANONICAL
    )
