"""Machine-readable library catalog (library/index.json) for agent-first access.

Agents search/download/validate without cloning the whole repo by fetching:
  - library/index.json (catalog)
  - library/assets/<id>/* (sparse checkout or raw GitHub URLs)

WP04: schema v2 adds geometric enrichment + structured search filters.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from .core import read
from .catalog_enrich import enrich_asset_dir
from .catalog_integrity import assert_index_valid, dedupe_index
from .quality_status import (
    _norm_legacy,
    is_production_selectable,
    is_series_candidate_selectable,
    usage_tier,
)

SCHEMA = "motionlib.library.index/2"
LEGACY_SCHEMA = "motionlib.library.index/1"


def asset_entry(manifest_path: Path, *, enrich: bool = True) -> dict[str, Any]:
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
    semantic = m.get("semantic") or {}
    status = _norm_legacy(quality.get("status") or m.get("acceptance_status")) or "IMPORTED"

    row: dict[str, Any] = {
        "id": m["id"],
        "description": semantic.get("description") or m.get("title") or "",
        "category": (m.get("tags") or ["uncategorized"])[0] if m.get("tags") else "uncategorized",
        "tags": list(m.get("tags") or []),
        "action_class": semantic.get("action_class"),
        "duration_s": round(float(m["frames"]) / float(m["fps"]), 4) if m.get("fps") else None,
        "fps": m.get("fps"),
        "frames": m.get("frames"),
        "body_channels": channels,
        "objects_contacts": contacts,
        "quality_status": status,
        "usage_tier": usage_tier(status),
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
        "previews": {
            "preview_mp4": "preview.mp4" in files or (path / "preview.mp4").exists(),
            "reference_stills": [],
        },
        "provenance": m.get("provenance") or source.get("provenance"),
        "rig": {"name": "motionlib-20", "motion_schema": "0.1"},
    }
    kf = path / "keyframes"
    if kf.is_dir():
        row["previews"]["reference_stills"] = sorted(p.name for p in kf.glob("*") if p.is_file())

    if enrich:
        enr = enrich_asset_dir(path, m)
        row["enrichment"] = {k: v for k, v in enr.items() if k not in ("motion_id",)}
        # Promote frequently searched fields to top level for agents + backward compat
        row["intensity"] = enr.get("intensity")
        row["body_regions"] = enr.get("body_regions") or []
        row["root_motion"] = enr.get("root_motion") or {}
        row["hands"] = enr.get("hands") or {}
        row["loopability"] = enr.get("loopability") or {}
        row["mirrorability"] = enr.get("mirrorability") or {}
        row["start_pose"] = enr.get("start_pose")
        row["end_pose"] = enr.get("end_pose")
        row["motion_phases"] = enr.get("motion_phases") or []
        row["key_poses"] = enr.get("key_poses") or []
        row["phases_semantic"] = enr.get("phases_semantic") or []

    return row


def build_index(library_root: Path, *, enrich: bool = True) -> dict[str, Any]:
    """Scan library_root/assets/*/manifest.json (or legacy library_root/*/manifest.json)."""
    library_root = Path(library_root)
    assets_dir = library_root / "assets"
    manifests = sorted(assets_dir.glob("*/manifest.json")) if assets_dir.is_dir() else []
    if not manifests:
        manifests = sorted(library_root.glob("*/manifest.json"))
    assets = [asset_entry(p, enrich=enrich) for p in manifests]
    return {
        "schema": SCHEMA,
        "count": len(assets),
        "assets": assets,
    }


def write_index(library_root: Path, out: Path | None = None, *, enrich: bool = True) -> dict[str, Any]:
    library_root = Path(library_root)
    idx = build_index(library_root, enrich=enrich)
    idx = dedupe_index(idx)
    assert_index_valid(idx, library_root)
    dest = Path(out) if out else Path(library_root) / "index.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(idx, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    return {"path": str(dest), **{k: idx[k] for k in ("schema", "count")}}


@dataclass
class CatalogFilter:
    """Structured catalog search (Python API + CLI JSON)."""

    query: str = ""
    production_only: bool = True
    series_candidate_only: bool = False
    quality_status: list[str] = field(default_factory=list)
    min_duration_s: float | None = None
    max_duration_s: float | None = None
    min_intensity: float | None = None
    max_intensity: float | None = None
    body_regions: list[str] = field(default_factory=list)
    has_hands: bool | None = None
    has_finger_tracks: bool | None = None
    locomotion: bool | None = None
    in_place: bool | None = None
    loopable: bool | None = None
    mirrorable: bool | None = None
    license: str | None = None
    source: str | None = None
    action_class: str | None = None
    tags_all: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CatalogFilter:
        known = {f.name for f in cls.__dataclass_fields__.values()}  # type: ignore[attr-defined]
        return cls(**{k: v for k, v in data.items() if k in known})


def _asset_blob(a: dict[str, Any]) -> str:
    parts = [
        a.get("description") or "",
        a.get("category") or "",
        a.get("action_class") or "",
        " ".join(a.get("tags") or []),
        " ".join(a.get("phases_semantic") or []),
        " ".join(a.get("body_regions") or []),
        a.get("id") or "",
    ]
    enr = a.get("enrichment") or {}
    parts.append(enr.get("description") or "")
    return " ".join(parts).casefold()


def _matches_filter(a: dict[str, Any], flt: CatalogFilter) -> bool:
    status = _norm_legacy(a.get("quality_status"))
    if flt.production_only and not is_production_selectable(status):
        return False
    if flt.series_candidate_only and not is_series_candidate_selectable(status):
        return False
    if flt.quality_status:
        want = {_norm_legacy(s) for s in flt.quality_status}
        if status not in want:
            return False

    dur = a.get("duration_s")
    if flt.min_duration_s is not None and (dur is None or dur < flt.min_duration_s):
        return False
    if flt.max_duration_s is not None and (dur is None or dur > flt.max_duration_s):
        return False

    inten = a.get("intensity")
    if flt.min_intensity is not None and (inten is None or inten < flt.min_intensity):
        return False
    if flt.max_intensity is not None and (inten is None or inten > flt.max_intensity):
        return False

    regions = {x.casefold() for x in (a.get("body_regions") or [])}
    if flt.body_regions:
        want = {r.casefold() for r in flt.body_regions}
        if not want.issubset(regions):
            return False

    hands = a.get("hands") or {}
    if flt.has_hands is True and not (hands.get("wrist_motion_active") or hands.get("has_finger_tracks")):
        return False
    if flt.has_hands is False and (hands.get("wrist_motion_active") or hands.get("has_finger_tracks")):
        return False
    if flt.has_finger_tracks is True and not hands.get("has_finger_tracks"):
        return False
    if flt.has_finger_tracks is False and hands.get("has_finger_tracks"):
        return False

    rm = a.get("root_motion") or {}
    if flt.locomotion is True and not rm.get("locomotion"):
        return False
    if flt.locomotion is False and rm.get("locomotion"):
        return False
    if flt.in_place is True and not rm.get("in_place"):
        return False
    if flt.in_place is False and rm.get("in_place"):
        return False

    loop = (a.get("loopability") or {}).get("loopable")
    if flt.loopable is True and not loop:
        return False
    if flt.loopable is False and loop:
        return False

    mir = (a.get("mirrorability") or {}).get("mirrorable")
    if flt.mirrorable is True and mir is False:
        return False
    if flt.mirrorable is False and mir is True:
        return False

    if flt.license and (a.get("license") or "").casefold() != flt.license.casefold():
        return False

    if flt.source:
        prov = a.get("provenance") or {}
        src = (prov.get("source") or "").casefold()
        if flt.source.casefold() not in src and flt.source.casefold() not in _asset_blob(a):
            return False

    if flt.action_class:
        ac = (a.get("action_class") or "").casefold()
        if flt.action_class.casefold() not in ac:
            return False

    if flt.tags_all:
        tags = " ".join(a.get("tags") or []).casefold()
        if not all(t.casefold() in tags for t in flt.tags_all):
            return False

    words = flt.query.casefold().split()
    if words and not all(w in _asset_blob(a) for w in words):
        return False
    return True


def search_index(
    index: dict[str, Any],
    query: str = "",
    *,
    production_only: bool | None = None,
    filters: CatalogFilter | dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Free-text + structured search over a catalog index."""
    if isinstance(filters, CatalogFilter):
        flt = filters
    elif isinstance(filters, dict):
        flt = CatalogFilter.from_dict(filters)
    else:
        flt = CatalogFilter()
    if query:
        flt = replace(flt, query=query)
    if production_only is not None:
        flt = replace(flt, production_only=production_only)
    elif not isinstance(filters, CatalogFilter):
        flt = replace(flt, production_only=True)
    if flt.quality_status:
        flt = replace(flt, production_only=False)
    return [a for a in index.get("assets") or [] if _matches_filter(a, flt)]


def search_assets(
    library_root: Path | None = None,
    index_path: Path | None = None,
    *,
    filters: CatalogFilter | dict[str, Any] | None = None,
    query: str = "",
    production_only: bool = True,
) -> list[dict[str, Any]]:
    """Python API: load index (or rebuild from library) and search."""
    if index_path:
        idx = json.loads(Path(index_path).read_text(encoding="utf8"))
    elif library_root:
        idx = build_index(Path(library_root), enrich=False)
    else:
        raise ValueError("library_root or index_path required")
    return search_index(idx, query, production_only=production_only, filters=filters)


def load_index(path: Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf8"))