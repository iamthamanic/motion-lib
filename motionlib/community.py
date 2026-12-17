"""Public catalog validation. Only canonical movement data is accepted."""

import hashlib
import json
import re
import tempfile
import zipfile
from pathlib import Path

import numpy as np

from .core import LIB, save, write_motion
from .rig import OFFSETS, N, P


def check(file):
    with zipfile.ZipFile(file) as z:
        allowed = {
            "manifest.json",
            "motion.json",
            "motion.bvh",
            "motion.glb",
            "validation.json",
            "contacts.json",
            "preview.mp4",
        }
        if (
            set(z.namelist()) != allowed
            or len(z.infolist()) != len(allowed)
            or sum(f.file_size for f in z.infolist()) > 48 * 1024**2
        ):
            raise ValueError("Community-Paket ungültig")
        m = json.loads(z.read("manifest.json"))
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
        for k in allowed - {"manifest.json"}:
            if hashlib.sha256(z.read(k)).hexdigest() != m["files"][k]:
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
        return m, root, q, a["fps"]


def install(file):
    m, root, q, fps = check(file)
    LIB.mkdir(parents=True, exist_ok=True)
    dest = LIB / m["id"]
    if dest.exists():
        raise ValueError("ID bereits vorhanden")
    with tempfile.TemporaryDirectory(dir=LIB.parent) as tmp:
        p = Path(tmp) / m["id"]
        p.mkdir()
        item = write_motion(
            p, m["title"], root, q, fps, dict(kind="community"), tags=m["tags"]
        )
        item.update(license=m["license"], credit=m["credit"])
        save(p / "manifest.json", item)
        p.rename(dest)
    return item


def index(base):
    entries = []
    for file in sorted(base.glob("*.zip")):
        m, *_ = check(file)
        if file.stem != m["id"]:
            raise ValueError("Dateiname muss ID sein")
        entries.append(
            {
                k: m[k]
                for k in ("id", "title", "tags", "credit", "license", "frames", "fps")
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
    """Community Library contribution steps (0.9.0)."""
    return [
        "Validate locally: motionlib validate ID",
        "Export community ZIP: motionlib community ID out.zip --license … --credit … --rights-confirmed",
        "Review title/tags for private data",
        "Place ZIP as <id>.zip in a catalog folder",
        "motionlib index folder > community/index.json",
        "Open a pull request per CONTRIBUTING.md — do not commit source video",
    ]
