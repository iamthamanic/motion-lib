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
_CMU_TITLE = re.compile(r"cmu\s*:\s*\d+_\d+", re.I)
_CLIP_ID_TITLE = re.compile(r"^\s*[\w-]+\s*:\s*\d+_\d+\s*/\s*\d+_\d+\s*$", re.I)

MOTION_KINDS: tuple[str, ...] = ("Alltag", "Kampf", "Sport", "Sonstiges")

_META_TAGS = frozenset(
    {
        "humanoid",
        "cmu",
        "cmu-mocap",
        "meshy",
        "mixamo",
        "accad",
        "quaternius",
        "catalog",
        "demo",
    }
)

_ACTION_CLASS_DE: dict[str, str] = {
    "walk": "geht",
    "walking": "geht",
    "run": "rennt",
    "running": "rennt",
    "jog": "joggt",
    "jogging": "joggt",
    "sprint": "sprintet",
    "sprinting": "sprintet",
    "jump": "springt",
    "jumping": "springt",
    "wave": "winkt",
    "waving": "winkt",
    "beckon": "winkt herbei",
    "beckoning": "winkt herbei",
    "sit": "sitzt",
    "sitting": "sitzt",
    "stand": "steht",
    "standing": "steht",
    "idle": "steht wartend",
    "dance": "tanzt",
    "dancing": "tanzt",
    "punch": "schlägt zu",
    "punching": "schlägt zu",
    "kick": "tritt",
    "kicking": "tritt",
    "fight": "kämpft",
    "fighting": "kämpft",
    "throw": "wirft",
    "throwing": "wirft",
    "lift": "hebt etwas",
    "lifting": "hebt etwas",
    "locomotion": "bewegt sich",
    "turn": "dreht sich",
    "turning": "dreht sich",
}

_KIND_HINTS: dict[str, frozenset[str]] = {
    "Kampf": frozenset(
        {
            "kampf",
            "fight",
            "fighting",
            "punch",
            "kick",
            "strike",
            "combat",
            "martial",
            "schlag",
            "schlagen",
            "boxen",
            "karate",
            "sword",
            "weapon",
        }
    ),
    "Sport": frozenset(
        {
            "sport",
            "run",
            "running",
            "sprint",
            "jog",
            "athletic",
            "exercise",
            "gym",
            "jump",
            "tennis",
            "basketball",
            "soccer",
            "football",
            "dance",
            "dancing",
        }
    ),
    "Alltag": frozenset(
        {
            "walk",
            "walking",
            "gehen",
            "alltag",
            "wave",
            "waving",
            "winken",
            "idle",
            "stand",
            "sit",
            "greet",
            "beckon",
            "beinarbeit",
            "seitwärts",
            "statisch",
        }
    ),
}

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
    if _CMU_TITLE.search(t) or _CLIP_ID_TITLE.match(t):
        return True
    if re.match(r"^[\w.-]+:\d+_\d+\s*/\s*\d+_\d+\s*$", t):
        return True
    if " " not in t and _FILELIKE.match(t) and ("_" in t or "-" in t or t.islower()):
        return True
    if not re.search(r"[äöüÄÖÜß]", t) and t.count(" ") < 2 and "/" in t:
        return True
    return False


def _motion_tag_set(tags: list[str]) -> set[str]:
    return {
        str(t).casefold()
        for t in tags
        if str(t).casefold() not in _META_TAGS
    }


def motion_kind_for_row(row: dict[str, Any]) -> str:
    """Coarse DE buckets: Alltag / Kampf / Sport / Sonstiges."""
    bits: list[str] = []
    for t in row.get("tags") or []:
        bits.append(str(t).casefold())
    if row.get("action_class"):
        bits.append(str(row["action_class"]).casefold())
    if row.get("category"):
        bits.append(str(row["category"]).casefold())
    sem = row.get("semantic") or {}
    if sem.get("action_class"):
        bits.append(str(sem["action_class"]).casefold())
    for t in sem.get("tags") or []:
        bits.append(str(t).casefold())
    blob = " ".join(bits)
    scores = {k: 0 for k in MOTION_KINDS}
    for kind, hints in _KIND_HINTS.items():
        for h in hints:
            if h in blob:
                scores[kind] += 1
    best = max(scores, key=lambda k: scores[k])
    if scores[best] > 0:
        return best
    hands = any("hand oben" in b for b in bits)
    if hands:
        return "Alltag"
    if "beinarbeit" in blob or "seitwärts" in blob:
        return "Alltag"
    return "Sonstiges"


def _hand_phrase(tags: list[str]) -> str:
    left = any(t.startswith("Hand oben") and "links" in t for t in tags)
    right = any(t.startswith("Hand oben") and "rechts" in t for t in tags)
    if left and right:
        return "mit beiden Händen"
    if left:
        return "mit der linken Hand"
    if right:
        return "mit der rechten Hand"
    if any(t.startswith("Hand oben") for t in tags):
        return "mit der Hand"
    return ""


def german_motion_sentence(
    tags: list[str],
    *,
    action_class: str | None = None,
    semantic_description: str | None = None,
    duration_s: float = 0.0,
    source_kind: str = "",
) -> str:
    """One-line German description for Studio list titles."""
    desc = (semantic_description or "").strip()
    if desc and not is_cryptic_title(desc):
        first = desc.split(".")[0].strip()
        if first and not is_cryptic_title(first):
            if not first.lower().startswith(("person ", "eine person", "der ", "die ")):
                first = f"Person {first[0].lower()}{first[1:]}" if first else "Person bewegt sich"
            return first[:120]

    ac = (action_class or "").strip().casefold()
    if ac:
        verb = _ACTION_CLASS_DE.get(ac)
        if verb:
            hand = _hand_phrase(tags)
            if hand and verb in ("winkt", "hebt etwas"):
                return f"Person {verb} {hand}."[:120].rstrip(".")
            return f"Person {verb}."[:120].rstrip(".")

    tagset = _motion_tag_set(tags)
    hands = _hand_phrase(tags)
    if hands:
        if "beinarbeit" in tagset or "seitwärts" in tagset:
            extra = "geht seitwärts" if "seitwärts" in tagset else "bewegt die Beine"
            return f"Person {extra} und winkt {hands}."[:120].rstrip(".")
        return f"Person winkt {hands}."[:120].rstrip(".")

    if "seitwärts" in tagset and "beinarbeit" in tagset:
        return "Person geht seitwärts."
    if "seitwärts" in tagset:
        return "Person bewegt sich seitwärts."
    if "beinarbeit" in tagset:
        return "Person geht oder läuft."
    if "höhenwechsel" in tagset:
        return "Person wechselt die Körperhaltung."
    if "statisch" in tagset:
        return "Person steht weitgehend still."

    leftovers = [
        t
        for t in tags
        if t.casefold() not in _META_TAGS and not t.startswith("Hand oben")
    ]
    if leftovers:
        return f"Person: {', '.join(leftovers[:2])}."[:120].rstrip(".")

    kind = source_kind if source_kind not in ("unknown", "", "bvh", "catalog") else "Bewegung"
    if duration_s >= 0.5:
        return f"Person bei {kind} ({duration_s:.1f} s)."
    return f"Person bei {kind}."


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
    if row.get("motion_kind"):
        add("category", str(row["motion_kind"]))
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


def display_title(m: dict[str, Any]) -> str:
    title = (m.get("title") or "").strip()
    sem = m.get("semantic") or {}
    fps = float(m.get("fps") or 24)
    frames = int(m.get("frames") or 0)
    duration_s = frames / max(fps, 1e-6)
    source = m.get("source") or {}
    source_kind = str(source.get("kind") or source.get("engine") or "Aufnahme")
    tags = list(m.get("tags") or [])
    action_class = sem.get("action_class") or m.get("action_class")
    sem_desc = sem.get("description") or m.get("semantic_description")

    if not is_cryptic_title(title):
        if title.lower().startswith("person "):
            return title[:120]
        if re.search(r"[.!?]$", title):
            return title[:120]
        return title[:120]

    sentence = german_motion_sentence(
        tags,
        action_class=str(action_class) if action_class else None,
        semantic_description=str(sem_desc) if sem_desc else None,
        duration_s=duration_s,
        source_kind=source_kind,
    )
    if not sentence.endswith((".", "!", "?")):
        sentence += "."
    return sentence[:120]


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
    row["motion_kind"] = motion_kind_for_row(row)
    row["library_tags"] = library_tags_for_row(row)
    return row


def _parse_iso_date(s: str) -> datetime | None:
    raw = (s or "").strip()
    if not raw:
        return None
    try:
        if len(raw) <= 10:
            return datetime.fromisoformat(raw + "T00:00:00+00:00")
        d = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if d.tzinfo is None:
            return d.replace(tzinfo=timezone.utc)
        return d
    except ValueError:
        return None


def filter_rows(
    rows: list[dict[str, Any]],
    *,
    filter_tags: list[str] | None = None,
    motion_kind: str = "",
    imported_since: str = "",
    imported_until: str = "",
    quality_status: str = "",
    body_region: str = "",
) -> list[dict[str, Any]]:
    want_tags = [t.strip().casefold() for t in (filter_tags or []) if t.strip()]
    kind = (motion_kind or "").strip()
    qstat = (quality_status or "").strip().casefold()
    region = (body_region or "").strip().casefold()
    since = _parse_iso_date(imported_since)
    until = _parse_iso_date(imported_until)
    if until:
        until = until.replace(hour=23, minute=59, second=59)

    out: list[dict[str, Any]] = []
    for row in rows:
        if kind and kind != "Alle" and row.get("motion_kind") != kind:
            continue
        if qstat and str(row.get("quality_status") or "").casefold() != qstat:
            continue
        if region:
            regions = " ".join(str(r).casefold() for r in (row.get("body_regions") or []))
            if region not in regions:
                continue
        if want_tags:
            hay = set()
            for t in row.get("tags") or []:
                hay.add(str(t).casefold())
            for t in row.get("library_tags") or []:
                if isinstance(t, dict) and t.get("label"):
                    hay.add(str(t["label"]).casefold())
            if not all(any(w in h or h in w for h in hay) for w in want_tags):
                continue
        if since or until:
            imp = _parse_iso_date(str(row.get("imported_at") or ""))
            if imp is None:
                if since or until:
                    continue
            else:
                if since and imp < since:
                    continue
                if until and imp > until:
                    continue
        out.append(row)
    return out


def dedupe_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for row in rows:
        k = row.get("duplicate_key") or row.get("id")
        if k in seen:
            continue
        seen.add(str(k))
        out.append(row)
    return out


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
        "motion_kind",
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
        row["motion_kind"] = motion_kind_for_row(row)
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


def list_items(
    query: str = "",
    field: str = "all",
    *,
    limit: int = 5000,
    filter_tags: list[str] | None = None,
    motion_kind: str = "",
    imported_since: str = "",
    imported_until: str = "",
    quality_status: str = "",
    body_region: str = "",
) -> list[dict[str, Any]]:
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

    rows = filter_rows(
        rows,
        filter_tags=filter_tags,
        motion_kind=motion_kind,
        imported_since=imported_since,
        imported_until=imported_until,
        quality_status=quality_status,
        body_region=body_region,
    )
    rows = rank_rows(rows, query, field)
    rows = dedupe_rows(rows)
    rows = [slim_row(r) for r in rows[:limit]]
    return rows


def filter_options() -> dict[str, Any]:
    """Distinct filter values for Studio modal (from current library snapshot)."""
    rows = _catalog_index_rows()
    catalog_ids = {r["id"] for r in rows}
    rows = rows + _local_only_rows(catalog_ids)
    tag_counts: dict[str, int] = {}
    for row in rows:
        for t in row.get("tags") or []:
            if str(t).casefold() in _META_TAGS:
                continue
            tag_counts[str(t)] = tag_counts.get(str(t), 0) + 1
        for lt in row.get("library_tags") or []:
            if not isinstance(lt, dict) or lt.get("kind") not in ("motion", "semantic", "action"):
                continue
            label = str(lt.get("label") or "")
            if label.casefold() in _META_TAGS:
                continue
            tag_counts[label] = tag_counts.get(label, 0) + 1
    tags = sorted(tag_counts.keys(), key=lambda x: (-tag_counts[x], x.casefold()))
    regions = sorted(
        {r for row in rows for r in (row.get("body_regions") or []) if r},
        key=str.casefold,
    )
    qualities = sorted(
        {str(row.get("quality_status") or "") for row in rows if row.get("quality_status")},
        key=str.casefold,
    )
    return {
        "motion_kinds": ["Alle", *MOTION_KINDS],
        "tags": tags[:120],
        "body_regions": regions,
        "quality_statuses": qualities,
    }