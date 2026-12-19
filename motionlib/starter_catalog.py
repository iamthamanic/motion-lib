"""StoryPipe starter catalog + regression references (WP07).

Builds a production-oriented motion set from library/index.json for agent
regression against IK/FK, joint limits, retargeting, contacts, transitions,
and hand-object scenarios. Selection prefers TECHNICALLY_VALIDATED packages
with ground contacts and StoryPipe hooks where available.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .catalog import SCHEMA as INDEX_SCHEMA
from .core import read
from .quality_status import FAIL, TECHNICALLY_VALIDATED, technical_checks

STARTER_SCHEMA = "motionlib.library.starter/1"

REGRESSION_AXES = (
    "ik_fk",
    "joint_limits",
    "retargeting",
    "ground_contacts",
    "motion_transitions",
    "collisions",
    "hand_object",
)

# Priority production roles (StoryPipe agents).
PRIORITY_ROLES = (
    "dialogue_gesture",
    "walk",
    "sit",
    "stand_up",
    "point",
    "wave",
    "grasp",
)

# Extra regression-only slots when no priority clip covers an axis well.
SUPPLEMENTAL_ROLES = (
    "regression_transition",
    "regression_collision",
)

ROLE_SEARCH: dict[str, list[str]] = {
    "dialogue_gesture": [
        r"idle_talking",
        r"sitting_talking",
        r"conversationgestures",
    ],
    "walk": [r"walk_formal_loop", r"male1_b3_walk", r"male2_b3_walk"],
    "sit": [r"sitting_enter", r"sitting_idle"],
    "stand_up": [r"sitting_exit", r"runtostand", r"standtowalk"],
    "point": [r"\binteract\b", r"spell_simple_shoot", r"point"],
    "wave": [r"winken", r"^wave-"],
    "grasp": [r"pickup_table", r"pickupbox", r"pick_up"],
    "regression_transition": [r"crouchtowalk", r"walktostand", r"standtowalk"],
    "regression_collision": [],  # filled via validation scan
}

# Hard pins override search (golden / proof assets).
PINNED_ROLE_ID: dict[str, str] = {
    "wave": "00000000000a",
}

ROLE_REGRESSION_AXES: dict[str, list[str]] = {
    "dialogue_gesture": ["ik_fk", "joint_limits", "retargeting", "ground_contacts"],
    "walk": ["ik_fk", "joint_limits", "retargeting", "ground_contacts", "motion_transitions"],
    "sit": ["ik_fk", "joint_limits", "ground_contacts", "motion_transitions"],
    "stand_up": ["ik_fk", "joint_limits", "ground_contacts", "motion_transitions"],
    "point": ["ik_fk", "joint_limits", "retargeting", "ground_contacts"],
    "wave": ["ik_fk", "joint_limits", "retargeting", "ground_contacts", "motion_transitions"],
    "grasp": ["ik_fk", "joint_limits", "hand_object", "ground_contacts"],
    "regression_transition": ["motion_transitions", "ik_fk", "joint_limits"],
    "regression_collision": ["collisions", "joint_limits", "ik_fk"],
}


@dataclass
class StarterEntry:
    role: str
    motion_id: str
    description: str
    quality_status: str
    regression_axes: list[str] = field(default_factory=list)
    objects_contacts: list[str] = field(default_factory=list)
    pinned: bool = False
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "role": self.role,
            "motion_id": self.motion_id,
            "description": self.description,
            "quality_status": self.quality_status,
            "regression_axes": self.regression_axes,
            "objects_contacts": list(self.objects_contacts),
            "pinned": self.pinned,
            "notes": self.notes,
        }


def _score_asset(row: dict[str, Any], *, validation: dict[str, Any] | None = None) -> int:
    score = 0
    qs = (row.get("quality_status") or "").upper().replace("-", "_")
    if qs == TECHNICALLY_VALIDATED:
        score += 24
    elif qs == "PRODUCTION_READY":
        score += 28
    elif qs == FAIL:
        score -= 1000
    elif qs in ("NEEDS_REVIEW", "PENDING_VISUAL_APPROVAL", "SERIES_CANDIDATE"):
        score += 12
    files = row.get("files") or []
    if "storypipe-hook.json" in files:
        score += 10
    if row.get("objects_contacts"):
        score += 8
    if row.get("reference_files"):
        score += 4
    dur = float(row.get("duration_s") or 99)
    if dur <= 6:
        score += 3
    elif dur <= 12:
        score += 1
    if validation:
        tech = technical_checks(validation)
        if tech["passed"]:
            score += 12
        overlap = validation.get("wrist_torso_overlap") or {}
        if overlap.get("left") or overlap.get("right"):
            score += 6
    return score


def _load_validation(library_root: Path, motion_id: str) -> dict[str, Any] | None:
    for base in (library_root / "assets" / motion_id, library_root / motion_id):
        vpath = base / "validation.json"
        if vpath.is_file():
            return read(vpath)
    return None


def _match_role(blob: str, role: str) -> bool:
    patterns = ROLE_SEARCH.get(role) or []
    if not patterns:
        return False
    for pat in patterns:
        if re.search(pat, blob, re.I):
            if role == "wave" and "ci-e2e" in blob:
                continue
            if role == "wave" and blob.strip() == "wave-input":
                continue
            return True
    return False


def _pick_collision_candidate(
    assets: list[dict[str, Any]], library_root: Path
) -> tuple[str, dict[str, Any]] | None:
    best: tuple[int, str, dict[str, Any]] | None = None
    for row in assets:
        if row.get("quality_status") != TECHNICALLY_VALIDATED:
            continue
        vid = row["id"]
        v = _load_validation(library_root, vid)
        if not v:
            continue
        overlap = v.get("wrist_torso_overlap") or {}
        n = len(overlap.get("left") or []) + len(overlap.get("right") or [])
        if n < 5:
            continue
        sc = _score_asset(row, validation=v) + min(n, 40)
        if best is None or sc > best[0]:
            best = (sc, vid, v)
    if best is None:
        return None
    return best[1], best[2]


def select_starter_entries(
    index: dict[str, Any],
    *,
    library_root: Path | None = None,
) -> list[StarterEntry]:
    """Pick one motion per role from the catalog index."""
    root = Path(library_root or "library")
    assets = list(index.get("assets") or [])
    used: set[str] = set()
    out: list[StarterEntry] = []

    all_roles = list(PRIORITY_ROLES) + list(SUPPLEMENTAL_ROLES)
    for role in all_roles:
        pinned = PINNED_ROLE_ID.get(role)
        if pinned:
            row = next((a for a in assets if a.get("id") == pinned), None)
            if row:
                out.append(
                    StarterEntry(
                        role=role,
                        motion_id=pinned,
                        description=row.get("description") or "",
                        quality_status=row.get("quality_status") or "",
                        regression_axes=list(ROLE_REGRESSION_AXES.get(role, [])),
                        objects_contacts=list(row.get("objects_contacts") or []),
                        pinned=True,
                        notes="Pinned golden/demo asset for StoryPipe regression.",
                    )
                )
                used.add(pinned)
                continue

        if role == "regression_collision":
            pick = _pick_collision_candidate(assets, root)
            if pick:
                vid, _v = pick
                row = next(a for a in assets if a["id"] == vid)
                out.append(
                    StarterEntry(
                        role=role,
                        motion_id=vid,
                        description=row.get("description") or "",
                        quality_status=row.get("quality_status") or "",
                        regression_axes=list(ROLE_REGRESSION_AXES.get(role, [])),
                        objects_contacts=list(row.get("objects_contacts") or []),
                        notes="Selected for wrist–torso overlap frames in validation.json.",
                    )
                )
                used.add(vid)
            continue

        candidates: list[tuple[int, dict[str, Any]]] = []
        for row in assets:
            mid = row.get("id") or ""
            if mid in used or not mid:
                continue
            blob = f"{row.get('description') or ''} {' '.join(row.get('tags') or [])}".casefold()
            if not _match_role(blob, role):
                continue
            v = _load_validation(root, mid)
            candidates.append((_score_asset(row, validation=v), row))
        candidates.sort(key=lambda t: t[0], reverse=True)
        if not candidates:
            continue
        _, row = candidates[0]
        mid = row["id"]
        used.add(mid)
        note = ""
        if row.get("quality_status") not in (TECHNICALLY_VALIDATED, "PRODUCTION_READY"):
            note = "Best available match; not yet TECHNICALLY_VALIDATED — gate with require_quality in production."
        out.append(
            StarterEntry(
                role=role,
                motion_id=mid,
                description=row.get("description") or "",
                quality_status=row.get("quality_status") or "",
                regression_axes=list(ROLE_REGRESSION_AXES.get(role, [])),
                objects_contacts=list(row.get("objects_contacts") or []),
                notes=note,
            )
        )
    return out


def load_starter_entry(
    role: str,
    *,
    library_root: Path | None = None,
    catalog_path: Path | None = None,
) -> dict[str, Any]:
    """Resolve one starter-catalog row by role (agents + WP12 regression)."""
    root = Path(library_root or "library")
    cpath = Path(catalog_path or root / "starter-catalog.json")
    if not cpath.is_file():
        raise FileNotFoundError(f"Starter catalog missing: {cpath}")
    doc = read(cpath)
    for entry in doc.get("entries") or []:
        if entry.get("role") == role:
            return dict(entry)
    raise ValueError(f"Unknown starter role: {role!r}")


def build_starter_catalog(
    library_root: Path | None = None,
    *,
    index_path: Path | None = None,
) -> dict[str, Any]:
    root = Path(library_root or "library")
    ipath = Path(index_path or root / "index.json")
    index = read(ipath) if ipath.is_file() else {"schema": INDEX_SCHEMA, "assets": []}
    entries = select_starter_entries(index, library_root=root)
    axes_covered = sorted({ax for e in entries for ax in e.regression_axes})
    return {
        "schema": STARTER_SCHEMA,
        "index_schema": index.get("schema"),
        "library_count": index.get("count"),
        "priority_roles": list(PRIORITY_ROLES),
        "regression_axes": list(REGRESSION_AXES),
        "axes_covered": axes_covered,
        "count": len(entries),
        "entries": [e.to_dict() for e in entries],
    }


def write_starter_catalog(
    library_root: Path | None = None,
    *,
    out: Path | None = None,
    index_path: Path | None = None,
) -> dict[str, Any]:
    root = Path(library_root or "library")
    doc = build_starter_catalog(root, index_path=index_path)
    dest = Path(out) if out else root / "starter-catalog.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    return {"path": str(dest), "count": doc["count"], "schema": doc["schema"]}


def run_entry_regression(
    entry: dict[str, Any],
    *,
    library_root: Path | None = None,
    rig_profiles: list[Path] | None = None,
) -> dict[str, Any]:
    """Run reproducible checks for one starter-catalog row."""
    from .storypipe_adapter import dual_rig_retarget_report, load_motion, retarget_motion
    from .tech_validate import validate_package_integrity

    root = Path(library_root or "library")
    mid = entry["motion_id"]
    path = root / "assets" / mid
    if not path.is_dir():
        path = root / mid
    pkg = validate_package_integrity(path)
    validation = read(path / "validation.json") if (path / "validation.json").is_file() else {}
    tech = technical_checks(validation if isinstance(validation, dict) else {})
    loaded = load_motion(mid, library_root=root)
    row: dict[str, Any] = {
        "role": entry.get("role"),
        "motion_id": mid,
        "package_valid": bool(pkg.get("package_valid")),
        "technical_passed": tech["passed"],
        "quality_status": loaded.quality_status,
        "regression_axes": entry.get("regression_axes") or [],
        "checks": {},
    }
    if rig_profiles and len(rig_profiles) >= 2 and "retargeting" in row["regression_axes"]:
        report = dual_rig_retarget_report(mid, rig_profiles, library_root=root)
        spans = [r["wrist_span_m"] for r in report["rigs"]]
        row["checks"]["retargeting"] = {
            "rigs": len(report["rigs"]),
            "wrist_span_monotonic": spans[1] > spans[0] if len(spans) >= 2 else None,
        }
    elif rig_profiles and "retargeting" in row["regression_axes"]:
        prof = read(rig_profiles[0])
        prof.setdefault("name", rig_profiles[0].stem)
        retarget_motion(loaded, prof)
        row["checks"]["retargeting"] = {"rig": prof["name"], "ok": True}
    if "ik_fk" in row["regression_axes"]:
        row["checks"]["ik_fk"] = {
            "fk_max_error_m": validation.get("fk_max_error_m"),
            "fk_mean_error_m": validation.get("fk_mean_error_m"),
        }
    if "joint_limits" in row["regression_axes"]:
        row["checks"]["joint_limits"] = {
            "jump_count": validation.get("jump_count", len(validation.get("jump_frames") or [])),
            "below_floor": len(validation.get("below_floor") or []),
        }
    if "ground_contacts" in row["regression_axes"]:
        row["checks"]["ground_contacts"] = {
            "objects_contacts": entry.get("objects_contacts") or [],
            "n_contacts": validation.get("n_contacts"),
        }
    if "collisions" in row["regression_axes"]:
        ov = validation.get("wrist_torso_overlap") or {}
        row["checks"]["collisions"] = {
            "wrist_torso_left": len(ov.get("left") or []),
            "wrist_torso_right": len(ov.get("right") or []),
            "max_penetration_m": validation.get("max_penetration_m"),
        }
    if "hand_object" in row["regression_axes"]:
        blob = (entry.get("description") or "").casefold()
        row["checks"]["hand_object"] = {
            "pickup_semantics": any(k in blob for k in ("pickup", "pick_up", "grasp")),
            "has_ground_contact": bool(entry.get("objects_contacts")),
        }
    if "motion_transitions" in row["regression_axes"]:
        row["checks"]["motion_transitions"] = {
            "description_suggests_transition": any(
                k in (entry.get("description") or "").casefold()
                for k in ("to", "exit", "enter", "stand", "crouch")
            ),
        }
    row["passed"] = row["package_valid"] and (
        row["technical_passed"] or entry.get("pinned")
    )
    return row


def run_starter_regression(
    catalog: dict[str, Any] | Path | None = None,
    *,
    library_root: Path | None = None,
    rig_profiles: list[Path] | None = None,
) -> dict[str, Any]:
    """Execute regression harness over all starter-catalog entries."""
    root = Path(library_root or "library")
    if catalog is None:
        cat_path = root / "starter-catalog.json"
        catalog = read(cat_path)
    elif isinstance(catalog, Path):
        catalog = read(catalog)
    profiles = rig_profiles or [
        Path("rig_profiles/small-rig.json"),
        Path("rig_profiles/tall-rig.json"),
    ]
    profiles = [p for p in profiles if p.is_file()]
    results = [
        run_entry_regression(e, library_root=root, rig_profiles=profiles)
        for e in catalog.get("entries") or []
    ]
    passed = sum(1 for r in results if r.get("passed"))
    return {
        "schema": f"{STARTER_SCHEMA}.regression_report",
        "catalog_schema": catalog.get("schema"),
        "count": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "axes_covered": catalog.get("axes_covered"),
        "results": results,
    }