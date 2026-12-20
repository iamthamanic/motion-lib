"""Enriched library rows for MotionLib Studio (`GET /items`).

Purpose: human-readable titles, filter dimensions, duplicate keys, import timestamps.
Catalog primary: repo ``library/index.json`` + ``library/assets/``; local sandbox optional.
Location: motionlib/studio_items.py
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

POSTER_FIT_VERSION = 2
_VIDEO_SOURCE_EXTS = frozenset({".mp4", ".mov", ".webm", ".mkv", ".m4v", ".avi"})
_MOTION_ONLY_SOURCE_KINDS = frozenset({"bvh", "cmu", "mocap", "skeleton"})

from .core import read
from .library_paths import (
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

# Studio / filter labels — keep raw status values for filtering.
QUALITY_STATUS_LABELS: dict[str, str] = {
    "TECHNICALLY_VALIDATED": "Technisch validiert",
    "PENDING_VISUAL_APPROVAL": "Visuelle Freigabe ausstehend",
    "SERIES_CANDIDATE": "Serien-Kandidat",
    "PRODUCTION_READY": "Produktionsbereit",
    "FAIL": "Fehlgeschlagen",
    "needs_review": "Manuelle Prüfung empfohlen",
    "contact_review": "Kontakt prüfen (Fuß/Boden)",
}

_catalog_rows_cache: tuple[float, list[dict[str, Any]]] | None = None


def quality_status_label(status: str) -> str:
    raw = (status or "").strip()
    if not raw:
        return ""
    return QUALITY_STATUS_LABELS.get(raw) or QUALITY_STATUS_LABELS.get(raw.upper()) or raw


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
        return "Person bewegt die Beine."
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
        add("quality", quality_status_label(str(row["quality_status"])))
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


def _sha256_file(path: Path, *, max_bytes: int | None = None) -> str | None:
    if not path.is_file():
        return None
    h = hashlib.sha256()
    with path.open("rb") as f:
        if max_bytes is None:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        else:
            h.update(f.read(max_bytes))
    return h.hexdigest()


def motion_sig_for_dir(motion_dir: Path, manifest: dict[str, Any]) -> str | None:
    stored = manifest.get("motion_signature") or manifest.get("motion_sig")
    if stored:
        return str(stored)
    motion_path = motion_dir / "motion.json"
    if not motion_path.is_file():
        return None
    try:
        from .dedup import motion_signature

        return motion_signature(read(motion_path))
    except (OSError, ValueError, KeyError, TypeError):
        return None


def preview_fingerprint(motion_dir: Path | None, files: dict | None) -> str | None:
    names = set((files or {}).keys())
    if motion_dir is not None and motion_dir.is_dir():
        for name in ("preview.mp4", "preview.jpg", "poster.jpg"):
            p = motion_dir / name
            if p.is_file():
                return f"{name}:{_sha256_file(p, max_bytes=512 * 1024)}"
        for name in names:
            if name.startswith("preview."):
                p = motion_dir / name
                if p.is_file():
                    return f"{name}:{_sha256_file(p, max_bytes=512 * 1024)}"
    for name in ("preview.mp4", "preview.jpg", "poster.jpg"):
        if name in names:
            return f"manifest:{name}"
    return None


def original_video_for(
    motion_id: str,
    motion_dir: Path | None,
    files: dict | None,
    source: dict[str, Any] | None,
) -> dict[str, str | None]:
    """Public URL for ingested source video, if any."""
    names = set((files or {}).keys())
    candidates: list[str] = []
    for prefer in ("source.mp4", "source.mov", "source.webm", "source.m4v"):
        candidates.append(prefer)
    for n in sorted(names):
        if n.startswith("source.") and Path(n).suffix.lower() in _VIDEO_SOURCE_EXTS:
            if n not in candidates:
                candidates.append(n)
    if motion_dir is not None and motion_dir.is_dir():
        for p in sorted(motion_dir.glob("source.*")):
            if p.suffix.lower() in _VIDEO_SOURCE_EXTS and p.name not in candidates:
                candidates.append(p.name)
    for name in candidates:
        if name in names or (
            motion_dir is not None and (motion_dir / name).is_file()
        ):
            return {"original_video": f"/items/{motion_id}/{name}", "original_video_status": "available"}
    kind = str((source or {}).get("kind") or "").casefold()
    if kind in _MOTION_ONLY_SOURCE_KINDS or (source or {}).get("dataset") == "cmu":
        return {"original_video": None, "original_video_status": "motion_only"}
    if names.intersection({"motion.bvh", "motion.json"}) and not any(
        n.startswith("source.") for n in names
    ):
        return {"original_video": None, "original_video_status": "motion_only"}
    return {"original_video": None, "original_video_status": "none"}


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


def _letterbox_bgr(frame, *, size: int = 480, pad: int = 32):
    import numpy as np

    import cv2

    h, w = frame.shape[:2]
    inner = max(size - 2 * pad, 64)
    scale = min(inner / max(w, 1), inner / max(h, 1))
    nw, nh = max(int(w * scale), 1), max(int(h * scale), 1)
    resized = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_AREA)
    canvas = np.full((size, size, 3), (37, 29, 25), np.uint8)
    x0 = (size - nw) // 2
    y0 = (size - nh) // 2
    canvas[y0 : y0 + nh, x0 : x0 + nw] = resized
    return canvas


def _poster_fit_ok(motion_dir: Path) -> bool:
    meta = motion_dir / "preview.poster.json"
    if not meta.is_file():
        return False
    try:
        data = json.loads(meta.read_text(encoding="utf8"))
    except (OSError, json.JSONDecodeError):
        return False
    return int(data.get("fit_version") or 0) >= POSTER_FIT_VERSION


def ensure_preview_poster(motion_dir: Path) -> Path:
    """JPEG poster for list thumbs; letterboxed from preview.mp4 when missing or stale."""
    import cv2

    jpg = motion_dir / "preview.jpg"
    mp4 = motion_dir / "preview.mp4"
    if jpg.is_file() and _poster_fit_ok(motion_dir) and (
        not mp4.is_file() or jpg.stat().st_mtime >= mp4.stat().st_mtime
    ):
        return jpg
    for alt in ("poster.jpg", "preview.webp"):
        p = motion_dir / alt
        if p.is_file() and not mp4.is_file():
            return p
    if not mp4.is_file():
        if jpg.is_file():
            return jpg
        raise FileNotFoundError("preview")
    cap = cv2.VideoCapture(str(mp4))
    try:
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        idx = min(max(frame_count // 2, 0), max(frame_count - 1, 0))
        if idx:
            cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = cap.read()
        if not ok or frame is None:
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, frame = cap.read()
    finally:
        cap.release()
    if not ok or frame is None:
        raise ValueError("Vorschau konnte nicht gelesen werden")
    frame = _letterbox_bgr(frame)
    cv2.imwrite(str(jpg), frame, [int(cv2.IMWRITE_JPEG_QUALITY), 86])
    (motion_dir / "preview.poster.json").write_text(
        json.dumps({"fit_version": POSTER_FIT_VERSION}, indent=0) + "\n",
        encoding="utf8",
    )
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
    """Primary collapse key (legacy); see ``dedupe_identity_keys`` for full rules."""
    keys = dedupe_identity_keys(m, display=display)
    return keys[0] if keys else f"id:{m.get('id')}"


def dedupe_identity_keys(
    m: dict[str, Any], *, display: str | None = None, polluted_shas: set[str] | None = None
) -> list[str]:
    keys: list[str] = []
    oid = (m.get("source_original_id") or "").strip().casefold()
    if oid:
        keys.append(f"oid:{oid}")
    sha = (m.get("source_sha256") or "").strip().lower()
    if sha and (not polluted_shas or sha not in polluted_shas):
        keys.append(f"file:{sha}")
    sig = m.get("motion_sig") or m.get("motion_signature")
    if sig:
        keys.append(f"sig:{sig}")
    mhash = m.get("motion_json_sha256")
    if mhash:
        keys.append(f"motionjson:{mhash}")
    fp = m.get("preview_fp")
    if fp:
        keys.append(f"preview:{fp}")
    if keys:
        return keys
    fps = float(m.get("fps") or 24)
    dur = round(int(m.get("frames") or 0) / max(fps, 1e-6), 2)
    name = (display or display_title(m)).casefold().strip()
    tags = "|".join(
        sorted(t.casefold() for t in (m.get("tags") or []) if t != "humanoid")[:8]
    )
    sk = str(m.get("source_kind") or "unknown").casefold()
    return [f"heur:{name}|{dur:.2f}|{sk}|{tags}"]


def near_display_fingerprint(m: dict[str, Any], *, display: str | None = None) -> str | None:
    fp = m.get("preview_fp")
    if not fp:
        return None
    fps = float(m.get("fps") or 24)
    dur = round(int(m.get("frames") or 0) / max(fps, 1e-6), 1)
    name = (display or m.get("display_title") or display_title(m)).casefold().strip()
    sk = str(m.get("source_kind") or "unknown").casefold()
    return f"near:{name}|{dur:.1f}|{sk}|{fp}"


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
    motion_dir = manifest_path.parent
    source = m.get("source") or {}
    files = m.get("files") if isinstance(m.get("files"), dict) else None
    row["source_original_id"] = source.get("original_id") or (m.get("provenance") or {}).get(
        "original_id"
    )
    row["source_sha256"] = source.get("sha256") or (m.get("provenance") or {}).get("checksum")
    row["motion_sig"] = motion_sig_for_dir(motion_dir, m)
    motion_json = motion_dir / "motion.json"
    row["motion_json_sha256"] = _sha256_file(motion_json) if motion_json.is_file() else None
    row["preview_fp"] = preview_fingerprint(motion_dir, files)
    row.update(original_video_for(str(row["id"]), motion_dir, files, source))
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
    thumbs = thumb_urls_for(str(row["id"]), motion_dir, files)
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


def dedupe_rows(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """Collapse identical clones; keep best-ranked survivor per identity key."""
    sha_counts: dict[str, int] = {}
    for row in rows:
        sha = str(row.get("source_sha256") or "").strip().lower()
        if sha:
            sha_counts[sha] = sha_counts.get(sha, 0) + 1
    polluted = {sha for sha, n in sha_counts.items() if n > 12}

    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for row in rows:
        disp = row.get("display_title") or display_title(row)
        keys = dedupe_identity_keys(row, display=disp, polluted_shas=polluted)
        near = near_display_fingerprint(row, display=disp)
        buckets = keys + ([near] if near else [])
        if any(b in seen for b in buckets):
            continue
        for b in buckets:
            seen.add(b)
        out.append(row)

    collapsed = max(0, len(rows) - len(out))
    if collapsed:
        logger.info(
            "MotionLib /items dedupe: %d Zeilen eingeklappt (%d → %d Karten)",
            collapsed,
            len(rows),
            len(out),
        )
    return out, collapsed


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
        "original_video",
        "original_video_status",
        "_search_score",
    )
    out = {k: row[k] for k in keep if k in row}
    # Full quality lives on GET /items/{id}; list rows stay minimal.
    files = row.get("files")
    if isinstance(files, dict):
        out["file_names"] = sorted(files.keys())
    return out


def _files_map_from_asset(a: dict[str, Any]) -> dict[str, bool]:
    raw = a.get("files")
    if isinstance(raw, dict):
        return {str(k): True for k in raw}
    if isinstance(raw, list):
        return {str(n): True for n in raw if n}
    return {}


def _row_from_catalog_asset(a: dict[str, Any]) -> dict[str, Any]:
    """Fast Studio list row from index.json only (no per-asset manifest I/O)."""
    mid = str(a.get("id") or "")
    tags = list(a.get("tags") or [])
    fps = float(a.get("fps") or 24)
    frames = int(a.get("frames") or 0)
    files = _files_map_from_asset(a)
    title = (a.get("description") or mid)[:100]
    mv = a.get("model_versions") or {}
    source_kind = str(mv.get("engine") or a.get("category") or "catalog")
    category = a.get("category")
    if category and str(category).casefold() in {"cmu", "bvh", "mocap"}:
        source_kind = str(category).casefold()
    prov = a.get("provenance") if isinstance(a.get("provenance"), dict) else {}
    dataset = str(prov.get("dataset") or category or "").casefold()
    source: dict[str, Any] = {"kind": source_kind}
    if dataset:
        source["dataset"] = dataset
    regions = list(a.get("body_regions") or []) or body_regions(tags)
    duration_s = a.get("duration_s")
    if duration_s is None:
        duration_s = round(frames / max(fps, 1e-6), 3)
    pseudo = {
        "id": mid,
        "title": title,
        "tags": tags,
        "fps": fps,
        "frames": frames,
        "quality": {"status": a.get("quality_status")},
        "source": source,
        "mode": mv.get("mode"),
        "category": category,
        "action_class": a.get("action_class"),
        "files": files,
    }
    row = dict(pseudo)
    row["display_title"] = display_title(pseudo)
    row["body_regions"] = regions
    row["quality_status"] = a.get("quality_status") or "needs_review"
    row["source_kind"] = source_kind
    row["duration_s"] = duration_s
    row["action_class"] = a.get("action_class")
    row["semantic_description"] = None
    row["imported_at"] = str(prov.get("imported_at") or a.get("imported_at") or "")
    row["source_original_id"] = prov.get("original_id") or a.get("source_original_id")
    row["source_sha256"] = prov.get("checksum") or a.get("source_sha256")
    row["duplicate_key"] = duplicate_key(row, display=row["display_title"])
    row["humanoid"] = "humanoid" in tags or (mv.get("mode") or "").lower() in (
        "humanoid",
        "body",
        "full",
    )
    row["library_origin"] = "catalog"
    thumbs = thumb_urls_for(mid, None, files)
    previews = a.get("previews") if isinstance(a.get("previews"), dict) else {}
    if previews.get("preview_mp4") and not thumbs["thumb_video"]:
        thumbs = {
            "thumb_poster": thumbs["thumb_poster"] or f"/items/{mid}/preview.jpg",
            "thumb_video": f"/items/{mid}/preview.mp4",
        }
    elif previews.get("preview_mp4") is False and not thumbs["thumb_poster"]:
        # Index knows there is no mp4; still allow stills listed in files.
        pass
    row["thumb_poster"] = thumbs["thumb_poster"]
    row["thumb_video"] = thumbs["thumb_video"]
    ov = original_video_for(mid, None, files, source)
    row.update(ov)
    row["motion_kind"] = motion_kind_for_row(row)
    row["library_tags"] = library_tags_for_row(row)
    return row


def _catalog_index_rows() -> list[dict[str, Any]]:
    """Build list rows from ``library/index.json`` (cached by mtime).

    Detail views still use ``enrich_manifest`` via ``get_item_row``. Listing must
    stay index-first so a 3k+ catalog does not block Studio on every refresh.
    """
    global _catalog_rows_cache
    idx_path = catalog_index_path()
    if not idx_path.is_file():
        return []
    try:
        mtime = idx_path.stat().st_mtime
    except OSError:
        return []
    if _catalog_rows_cache is not None and _catalog_rows_cache[0] == mtime:
        return _catalog_rows_cache[1]
    try:
        idx = json.loads(idx_path.read_text(encoding="utf8"))
    except (OSError, json.JSONDecodeError):
        return []
    rows: list[dict[str, Any]] = []
    for a in idx.get("assets") or []:
        if not a.get("id"):
            continue
        try:
            rows.append(_row_from_catalog_asset(a))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    _catalog_rows_cache = (mtime, rows)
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
    rows, dedupe_collapsed = dedupe_rows(rows)
    if dedupe_collapsed:
        logger.info("/items: %d Duplikate ausgeblendet", dedupe_collapsed)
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