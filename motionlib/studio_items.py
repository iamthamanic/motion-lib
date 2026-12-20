"""Enriched library rows for MotionLib Studio (`GET /items`).

Purpose: human-readable titles, filter dimensions, duplicate keys, import timestamps.
Catalog primary: repo ``library/index.json`` + ``library/assets/``; local sandbox optional.
Location: motionlib/studio_items.py
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .core import read
from .library_paths import (
    catalog_assets_dir,
    catalog_index_path,
    local_library,
    manifest_paths_newest_first,
    resolve_motion_dir,
)
from .library_search import rank_rows

_CRYPTO_STEM = re.compile(
    r"^(cam\d+|capture\d*|video\d*|clip\d*|test\d*|motion\d*|take\d*)$",
    re.I,
)
_HEX_ID = re.compile(r"^[a-f0-9]{12}$")
_FILELIKE = re.compile(r"^[\w.-]{1,48}$")

SEARCH_FIELDS: list[dict[str, str]] = [
    {"id": "all", "label": "Alle Felder"},
    {"id": "title", "label": "Titel"},
    {"id": "tags", "label": "Tags"},
    {"id": "body_region", "label": "Körperregion"},
    {"id": "quality_status", "label": "Qualitätsstatus"},
    {"id": "source", "label": "Quelle"},
    {"id": "duration", "label": "Dauer"},
    {"id": "typ", "label": "Typ / Humanoid"},
]


def is_cryptic_title(title: str) -> bool:
    t = (title or "").strip()
    if len(t) < 3:
        return True
    if _HEX_ID.match(t):
        return True
    if _CRYPTO_STEM.match(t):
        return True
    if " " not in t and _FILELIKE.match(t) and ("_" in t or "-" in t or t.islower()):
        return True
    return False


def library_tags_for_row(row: dict[str, Any]) -> list[dict[str, str]]:
    """Normalized tag chips for Studio list (motion, region, source, action, …)."""
    out: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()

    def add(kind: str, label: str) -> None:
        text = (label or "").strip()[:60]
        if not text:
            return
        key = (kind, text.casefold())
        if key in seen:
            return
        seen.add(key)
        out.append(
            {
                "kind": kind,
                "label": text,
                "id": re.sub(r"[^a-z0-9äöüß]+", "-", text.casefold()).strip("-")[:48]
                or kind,
            }
        )

    for t in row.get("tags") or []:
        if t == "humanoid":
            add("body", "Humanoid")
        else:
            add("motion", str(t))
    for r in row.get("body_regions") or []:
        add("region", str(r))
    if row.get("action_class"):
        add("action", str(row["action_class"]))
    if row.get("source_kind") and str(row["source_kind"]).lower() not in ("unknown", ""):
        add("source", str(row["source_kind"]))
    if row.get("quality_status"):
        add("quality", str(row["quality_status"]))
    if row.get("category"):
        add("category", str(row["category"]))
    sem = row.get("semantic") or {}
    if sem.get("locomotion"):
        add("locomotion", str(sem["locomotion"]))
    for t in sem.get("tags") or []:
        add("semantic", str(t))
    if row.get("humanoid") and not any(x["label"] == "Humanoid" for x in out):
        add("body", "Humanoid")
    return out[:18]


def thumb_urls_for(motion_id: str, motion_dir: Path | None, files: dict | None) -> dict[str, str | None]:
    names = set((files or {}).keys())
    d = motion_dir
    has_mp4 = "preview.mp4" in names or (d is not None and (d / "preview.mp4").is_file())
    has_img = any(
        n in names or (d is not None and (d / n).is_file())
        for n in ("preview.jpg", "poster.jpg", "preview.webp")
    )
    poster = f"/items/{motion_id}/preview.jpg" if (has_mp4 or has_img) else None
    video = f"/items/{motion_id}/preview.mp4" if has_mp4 else None
    return {"thumb_poster": poster, "thumb_video": video}


def ensure_preview_poster(motion_dir: Path) -> Path:
    """JPEG poster for list thumbs; extracted from preview.mp4 when missing."""
    jpg = motion_dir / "preview.jpg"
    if jpg.is_file():
        return jpg
    for alt in ("poster.jpg", "preview.webp"):
        p = motion_dir / alt
        if p.is_file():
            return p
    mp4 = motion_dir / "preview.mp4"
    if not mp4.is_file():
        raise FileNotFoundError("preview")
    import cv2

    cap = cv2.VideoCapture(str(mp4))
    try:
        ok, frame = cap.read()
    finally:
        cap.release()
    if not ok or frame is None:
        raise ValueError("Vorschau konnte nicht gelesen werden")
    cv2.imwrite(str(jpg), frame, [int(cv2.IMWRITE_JPEG_QUALITY), 84])
    return jpg


def body_regions(tags: list[str]) -> list[str]:
    regions: list[str] = []
    for tag in tags:
        if "Hand oben" in tag:
            regions.append("Arme / Oberkörper")
        elif tag == "Beinarbeit":
            regions.append("Beine")
        elif tag in ("Höhenwechsel", "seitwärts", "statisch"):
            regions.append("Ganzkörper")
    return list(dict.fromkeys(regions))


def suggest_title_from_tags(tags: list[str], *, duration_s: float, source_kind: str) -> str:
    motion = [t for t in tags if t not in ("humanoid",) and not t.startswith("Hand oben")]
    hands = [t for t in tags if t.startswith("Hand oben")]
    bits: list[str] = []
    if motion:
        bits.extend(motion[:2])
    elif hands:
        bits.append(hands[0])
    if not bits:
        kind = source_kind if source_kind not in ("unknown", "") else "Bewegung"
        return f"{kind} · {duration_s:.1f} s"
    label = " · ".join(bits)
    if duration_s >= 0.5:
        label += f" ({duration_s:.1f} s)"
    return label[:100]


def display_title(m: dict[str, Any]) -> str:
    title = (m.get("title") or "").strip()
    sem = m.get("semantic") or {}
    fps = float(m.get("fps") or 24)
    frames = int(m.get("frames") or 0)
    duration_s = frames / max(fps, 1e-6)
    source = m.get("source") or {}
    source_kind = str(source.get("kind") or source.get("engine") or "Aufnahme")

    if sem.get("action_class") and is_cryptic_title(title):
        return str(sem["action_class"]).strip()[:100]
    desc = (sem.get("description") or "").strip()
    if desc and is_cryptic_title(title):
        short = desc.split(".")[0].strip() or desc
        return short[:100]
    if not is_cryptic_title(title):
        return title[:100]
    return suggest_title_from_tags(list(m.get("tags") or []), duration_s=duration_s, source_kind=source_kind)


def duplicate_key(m: dict[str, Any], *, display: str | None = None) -> str:
    stored = m.get("motion_signature") or m.get("motion_sig")
    if stored:
        return f"sig:{stored}"
    fps = float(m.get("fps") or 24)
    dur = round(int(m.get("frames") or 0) / max(fps, 1e-6), 2)
    name = (display or display_title(m)).casefold().strip()
    tags = "|".join(
        sorted(t.casefold() for t in (m.get("tags") or []) if t != "humanoid")[:8]
    )
    return f"heur:{name}|{dur:.2f}|{tags}"


def imported_at_iso(m: dict[str, Any], manifest_path: Path) -> str:
    raw = m.get("imported_at") or m.get("created_at")
    if isinstance(raw, (int, float)):
        return datetime.fromtimestamp(raw, tz=timezone.utc).isoformat()
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return datetime.fromtimestamp(manifest_path.stat().st_mtime, tz=timezone.utc).isoformat()


def enrich_manifest(manifest_path: Path) -> dict[str, Any]:
    m = read(manifest_path)
    sem = m.get("semantic") or {}
    quality = m.get("quality") or {}
    source = m.get("source") or {}
    tags = list(m.get("tags") or [])
    fps = float(m.get("fps") or 24)
    frames = int(m.get("frames") or 0)
    disp = display_title(m)

    row = dict(m)
    row["display_title"] = disp
    row["body_regions"] = body_regions(tags)
    row["quality_status"] = (
        quality.get("status") or m.get("acceptance_status") or "needs_review"
    )
    row["source_kind"] = str(source.get("kind") or source.get("engine") or "unknown")
    row["duration_s"] = round(frames / max(fps, 1e-6), 3)
    row["action_class"] = sem.get("action_class")
    row["semantic_description"] = sem.get("description")
    row["imported_at"] = imported_at_iso(m, manifest_path)
    row["duplicate_key"] = duplicate_key(m, display=disp)
    row["humanoid"] = "humanoid" in tags or (m.get("mode") or "").lower() in (
        "humanoid",
        "body",
        "full",
    )
    row["library_origin"] = (
        "local"
        if str(manifest_path).startswith(str(local_library()))
        else "catalog"
    )
    thumbs = thumb_urls_for(
        str(row["id"]), manifest_path.parent, row.get("files") if isinstance(row.get("files"), dict) else None
    )
    row["thumb_poster"] = thumbs["thumb_poster"]
    row["thumb_video"] = thumbs["thumb_video"]
    row["library_tags"] = library_tags_for_row(row)
    return row


def slim_row(row: dict[str, Any]) -> dict[str, Any]:
    """List payload without heavy nested blobs."""
    keep = (
        "id",
        "title",
        "display_title",
        "tags",
        "fps",
        "frames",
        "mode",
        "duration_s",
        "quality_status",
        "source_kind",
        "body_regions",
        "action_class",
        "semantic_description",
        "imported_at",
        "duplicate_key",
        "humanoid",
        "library_origin",
        "category",
        "library_tags",
        "thumb_poster",
        "thumb_video",
        "_search_score",
    )
    out = {k: row[k] for k in keep if k in row}
    # Full quality lives on GET /items/{id}; list rows stay minimal.
    files = row.get("files")
    if isinstance(files, dict):
        out["file_names"] = sorted(files.keys())
    return out


def _catalog_index_rows() -> list[dict[str, Any]]:
    idx_path = catalog_index_path()
    if not idx_path.is_file():
        return []
    try:
        idx = json.loads(idx_path.read_text(encoding="utf8"))
    except (OSError, json.JSONDecodeError):
        return []
    assets_dir = catalog_assets_dir()
    rows: list[dict[str, Any]] = []
    for a in idx.get("assets") or []:
        mid = a.get("id")
        if not mid:
            continue
        mpath = assets_dir / mid / "manifest.json"
        if mpath.is_file():
            try:
                rows.append(enrich_manifest(mpath))
                continue
            except (OSError, ValueError, KeyError):
                pass
        fps = float(a.get("fps") or 24)
        frames = int(a.get("frames") or 0)
        tags = list(a.get("tags") or [])
        title = (a.get("description") or mid)[:100]
        pseudo = {
            "id": mid,
            "title": title,
            "tags": tags,
            "fps": fps,
            "frames": frames,
            "quality": {"status": a.get("quality_status")},
            "source": {"kind": (a.get("model_versions") or {}).get("engine") or "catalog"},
            "mode": (a.get("model_versions") or {}).get("mode"),
            "category": a.get("category"),
        }
        row = dict(pseudo)
        row["display_title"] = display_title(pseudo)
        row["body_regions"] = body_regions(tags)
        row["quality_status"] = a.get("quality_status") or "needs_review"
        row["source_kind"] = str((a.get("model_versions") or {}).get("engine") or "catalog")
        row["duration_s"] = a.get("duration_s") or round(frames / max(fps, 1e-6), 3)
        row["action_class"] = None
        row["semantic_description"] = None
        row["imported_at"] = ""
        row["duplicate_key"] = duplicate_key(pseudo, display=row["display_title"])
        row["humanoid"] = "humanoid" in tags
        row["library_origin"] = "catalog"
        mpath_full = assets_dir / mid
        thumbs = thumb_urls_for(
            mid,
            mpath_full if mpath_full.is_dir() else None,
            read(mpath).get("files") if mpath.is_file() else None,
        )
        row["thumb_poster"] = thumbs["thumb_poster"]
        row["thumb_video"] = thumbs["thumb_video"]
        row["library_tags"] = library_tags_for_row(row)
        rows.append(row)
    return rows


def _local_only_rows(catalog_ids: set[str]) -> list[dict[str, Any]]:
    lib = local_library()
    if not lib.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for fp in sorted(
        lib.glob("*/manifest.json"), key=lambda p: p.stat().st_mtime, reverse=True
    ):
        if fp.parent.name in catalog_ids:
            continue
        try:
            out.append(enrich_manifest(fp))
        except (OSError, ValueError, KeyError):
            continue
    return out


def get_item_row(motion_id: str, *, full: bool = True) -> dict[str, Any]:
    path = resolve_motion_dir(motion_id) / "manifest.json"
    row = enrich_manifest(path)
    return row if full else slim_row(row)


def list_items(query: str = "", field: str = "all", *, limit: int = 5000) -> list[dict[str, Any]]:
    field = (field or "all").strip().lower()
    if field not in {f["id"] for f in SEARCH_FIELDS}:
        field = "all"

    catalog_rows = _catalog_index_rows()
    catalog_ids = {r["id"] for r in catalog_rows}
    if not catalog_rows:
        for fp in manifest_paths_newest_first():
            if fp.parent.name.startswith("_"):
                continue
            try:
                catalog_rows.append(enrich_manifest(fp))
            except (OSError, ValueError, KeyError):
                continue
        catalog_ids = {r["id"] for r in catalog_rows if r.get("library_origin") == "catalog"}

    local_rows = _local_only_rows(catalog_ids)
    rows = catalog_rows + local_rows

    rows = rank_rows(rows, query, field)
    rows = [slim_row(r) for r in rows[:limit]]
    return rows