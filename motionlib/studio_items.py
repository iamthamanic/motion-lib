"""Enriched library rows for MotionLib Studio (`GET /items`).

Purpose: human-readable titles, filter dimensions, duplicate keys, import timestamps.
Location: motionlib/studio_items.py
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .core import LIB, read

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
    return row


def _field_blob(row: dict[str, Any], field: str) -> str:
    if field == "title":
        return f"{row.get('title', '')} {row.get('display_title', '')}"
    if field == "tags":
        return " ".join(row.get("tags") or [])
    if field == "body_region":
        return " ".join(row.get("body_regions") or [])
    if field == "quality_status":
        return str(row.get("quality_status") or "")
    if field == "source":
        src = row.get("source") or {}
        return " ".join(
            str(x)
            for x in (
                row.get("source_kind"),
                src.get("engine"),
                src.get("estimator"),
                src.get("mode"),
            )
            if x
        )
    if field == "duration":
        return f"{row.get('duration_s', '')} {row.get('frames', '')} fps {row.get('fps', '')}"
    if field == "typ":
        mode = str(row.get("mode") or "")
        return "humanoid " + mode + " " + " ".join(row.get("tags") or [])
    return " ".join(
        str(x)
        for x in (
            row.get("title"),
            row.get("display_title"),
            " ".join(row.get("tags") or []),
            row.get("semantic_description"),
            row.get("action_class"),
            row.get("quality_status"),
            row.get("source_kind"),
            " ".join(row.get("body_regions") or []),
            row.get("duration_s"),
            row.get("mode"),
            row.get("id"),
        )
        if x
    )


def list_items(query: str = "", field: str = "all") -> list[dict[str, Any]]:
    if not LIB.is_dir():
        return []
    field = (field or "all").strip().lower()
    if field not in {f["id"] for f in SEARCH_FIELDS}:
        field = "all"

    rows: list[dict[str, Any]] = []
    for fp in sorted(
        LIB.glob("*/manifest.json"), key=lambda p: p.stat().st_mtime, reverse=True
    ):
        try:
            rows.append(enrich_manifest(fp))
        except (OSError, ValueError, KeyError):
            continue

    words = query.casefold().split()
    if not words:
        return rows

    out: list[dict[str, Any]] = []
    for row in rows:
        blob = _field_blob(row, field).casefold()
        if all(w in blob for w in words):
            out.append(row)
    return out