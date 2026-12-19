"""Machine-readable library catalog (library/index.json) for agent-first access.

Agents search/download/validate without cloning the whole repo by fetching:
  - library/index.json (catalog)
  - library/assets/<id>/* (sparse checkout or raw GitHub URLs)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .core import read
from .quality_status import is_production_selectable

SCHEMA = "motionlib.library.index/1"


def asset_entry(manifest_path: Path) -> dict[str, Any]:
    """Build one catalog row from an asset directory's manifest.json."""
    path = manifest_path.parent
    m = read(manifest_path)
    quality = m.get("quality") or {}
    files = sorted((m.get("files") or {}).keys())
    channels = ["body"]
    if (path / "hands.json").exists() or "hands.json" in files:
        channels.append("hands")
    if (path / "face.json").exists() or "face.json" in files:
        channels.append("face")
    contacts = []
    cpath = path / "contacts.json"
    if cpath.exists():
        raw = read(cpath)
        if isinstance(raw, list):
            contacts = sorted({c.get("type") for c in raw if isinstance(c, dict) and c.get("type")})
    source = m.get("source") or {}
    return {
        "id": m["id"],
        "description": m.get("title") or "",
        "category": (m.get("tags") or ["uncategorized"])[0] if m.get("tags") else "uncategorized",
        "tags": list(m.get("tags") or []),
        "duration_s": round(float(m["frames"]) / float(m["fps"]), 4) if m.get("fps") else None,
        "fps": m.get("fps"),
        "frames": m.get("frames"),
        "body_channels": channels,
        "objects_contacts": contacts,
        "quality_status": quality.get("status") or m.get("acceptance_status") or "IMPORTED",
        "reference_files": [n for n in ("reference.json", "keyframes") if (path / n).exists()],
        "schema_version": m.get("version", "0.1"),
        "model_versions": {
            "engine": source.get("engine"),
            "mode": m.get("mode") or source.get("mode"),
            "estimator": source.get("estimator"),
        },
        "license": m.get("license", "unreviewed"),
        "credit": m.get("credit"),
        "path": f"assets/{m['id']}",
        "files": files,
    }


def build_index(library_root: Path) -> dict[str, Any]:
    """Scan library_root/assets/*/manifest.json (or legacy library_root/*/manifest.json)."""
    library_root = Path(library_root)
    assets_dir = library_root / "assets"
    manifests = sorted(assets_dir.glob("*/manifest.json")) if assets_dir.is_dir() else []
    if not manifests:
        # Legacy flat layout (~/.motionlib/library/<id>/)
        manifests = sorted(library_root.glob("*/manifest.json"))
    assets = [asset_entry(p) for p in manifests]
    return {
        "schema": SCHEMA,
        "count": len(assets),
        "assets": assets,
    }


def write_index(library_root: Path, out: Path | None = None) -> dict[str, Any]:
    idx = build_index(library_root)
    dest = Path(out) if out else Path(library_root) / "index.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(idx, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    return {"path": str(dest), **{k: idx[k] for k in ("schema", "count")}}


def search_index(
    index: dict[str, Any], query: str = "", *, production_only: bool = False
) -> list[dict[str, Any]]:
    words = query.casefold().split()
    out = []
    for a in index.get("assets") or []:
        if production_only and not is_production_selectable(a.get("quality_status")):
            continue
        blob = " ".join(
            [
                a.get("description") or "",
                a.get("category") or "",
                " ".join(a.get("tags") or []),
                a.get("id") or "",
            ]
        ).casefold()
        if all(w in blob for w in words):
            out.append(a)
    return out
