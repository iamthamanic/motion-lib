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
        "quality_status": quality.get("status") or m.get("acceptance_status") or "needs_review",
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


def search_index(index: dict[str, Any], query: str = "") -> list[dict[str, Any]]:
    from .library_search import rank_rows

    assets = list(index.get("assets") or [])
    rows = []
    for a in assets:
        rows.append(
            {
                "id": a.get("id"),
                "title": a.get("description") or "",
                "display_title": a.get("description") or "",
                "tags": a.get("tags") or [],
                "category": a.get("category"),
                "quality_status": a.get("quality_status"),
                "duration_s": a.get("duration_s"),
                "action_class": None,
                "semantic_description": None,
                "body_regions": [],
                "source_kind": (a.get("model_versions") or {}).get("engine"),
            }
        )
    ranked = rank_rows(rows, query, "all")
    by_id = {a["id"]: a for a in assets}
    return [by_id[r["id"]] for r in ranked if r.get("id") in by_id]
