"""CI import batch: validate → approve / quarantine → catalog-ready packages."""

from __future__ import annotations

import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .acceptance import FAIL, applicability_from_validation, evaluate, from_validation
from .catalog import write_index
from .core import digest, file_digests, read, save, validate
from .license_gate import gate_for_publish
from .quality_status import QUARANTINED, TECHNICALLY_VALIDATED, classify_quality_status
from .tech_validate import measure_motion_acceptance, validate_package_integrity

_ASSET_ID = re.compile(r"^[0-9a-f]{12}$")


def _rig_import_applicability(path: Path, validation: dict[str, Any]) -> dict[str, str]:
    app = applicability_from_validation(validation)
    man = read(path / "manifest.json")
    engine = (man.get("source") or {}).get("engine")
    kind = (man.get("source") or {}).get("kind")
    if engine == "motionlib-importer" or kind in ("bvh", "fbx", "rig", "c3d", "amc"):
        for key in (
            "hand_object_contact_mm",
            "unintended_penetration_mm",
            "person_id_swaps",
            "synthetic_3d_mpjpe_mm",
            "real_mono_mpjpe_mm",
            "real_multicam_mpjpe_mm",
        ):
            app.setdefault(key, "NOT_APPLICABLE")
    return app


def evaluate_publish_acceptance(path: Path) -> dict[str, Any]:
    validation = read(path / "validation.json")
    app = _rig_import_applicability(path, validation)
    measured = from_validation(validation)
    if measured.get("implausible_joint_jumps") is None:
        measured["implausible_joint_jumps"] = int(validation.get("jump_count") or 0)
    return evaluate({"package_valid": True}, measured, applicability=app)


def assess_asset(path: Path) -> dict[str, Any]:
    path = Path(path)
    if not _ASSET_ID.match(path.name):
        return {"id": path.name, "decision": "reject", "reason": "invalid_asset_id"}
    if any(path.glob("source.*")):
        return {"id": path.name, "decision": "reject", "reason": "source_media_present"}
    pkg = validate_package_integrity(path)
    if not pkg.get("package_valid"):
        return {"id": path.name, "decision": "reject", "reason": pkg.get("error", "package_invalid")}
    man = read(path / "manifest.json")
    prov = man.get("provenance") or (man.get("source") or {}).get("provenance") or {}
    gate = gate_for_publish(prov)
    if gate["status"] == "quarantine" or not gate.get("allow_public"):
        return {"id": path.name, "decision": "quarantine", "reason": gate.get("reason") or "license_not_public", "license_gate": gate}
    validation = read(path / "validation.json")
    motion = measure_motion_acceptance(path, quality=validation)
    if not motion["technical"]["passed"]:
        return {"id": path.name, "decision": "reject", "reason": "technical_failed", "technical": motion["technical"]}
    acc = evaluate_publish_acceptance(path)
    if acc["status"] == FAIL:
        return {"id": path.name, "decision": "reject", "reason": "acceptance_fail", "acceptance": acc}
    qstatus = classify_quality_status(validation, publication=man.get("publication"), acceptance_passed=acc["status"] == "PASS")
    if qstatus in (QUARANTINED, FAIL):
        return {"id": path.name, "decision": "quarantine", "reason": f"quality_{qstatus}"}
    return {"id": path.name, "decision": "publish", "acceptance": acc, "technical": motion["technical"], "quality_status": qstatus or TECHNICALLY_VALIDATED, "motion_sha256": digest(path / "motion.json")}


def _staging_root(library_root: Path) -> Path:
    return Path(library_root) / "_import_staging" / "assets"


def _quarantine_root(library_root: Path) -> Path:
    return Path(library_root) / "_quarantine"


def promote_asset(path: Path, *, library_root: Path, assessment: dict[str, Any] | None = None) -> dict[str, Any]:
    path = Path(path)
    library_root = Path(library_root)
    assets_dir = library_root / "assets"
    row = assessment or assess_asset(path)
    if row["decision"] != "publish":
        return {**row, "promoted": False}
    dest = assets_dir / path.name
    motion_sha = row.get("motion_sha256") or digest(path / "motion.json")
    if dest.exists() and digest(dest / "motion.json") == motion_sha:
        return {**row, "promoted": False, "idempotent": True}
    if dest.exists():
        raise ValueError(f"asset {path.name} exists with different motion.json")
    shutil.copytree(path, dest)
    if "_import_staging" in str(path):
        shutil.rmtree(path, ignore_errors=True)
    man = read(dest / "manifest.json")
    man["files"] = file_digests(dest)
    man["publication"] = {"status": "published", "visibility": "public", "allow_public": True, "acceptance": row["acceptance"]["status"], "quality_status": row.get("quality_status"), "published_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    q = read(dest / "validation.json")
    q["status"] = row.get("quality_status") or TECHNICALLY_VALIDATED
    save(dest / "validation.json", q)
    save(dest / "manifest.json", man)
    validate(dest)
    return {**row, "promoted": True, "path": str(dest)}


def quarantine_asset(path: Path, *, library_root: Path, assessment: dict[str, Any]) -> Path:
    path = Path(path).resolve()
    dest = _quarantine_root(library_root) / path.name
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        shutil.rmtree(dest)
    shutil.move(str(path), str(dest))
    man = read(dest / "manifest.json")
    man["publication"] = {"status": "quarantine", "visibility": "quarantine", "reason": assessment.get("reason")}
    man["files"] = file_digests(dest)
    save(dest / "manifest.json", man)
    (dest / "quarantine.json").write_text(json.dumps(assessment, indent=2) + "\n", encoding="utf8")
    return dest


def collect_candidate_ids(import_report: dict[str, Any]) -> list[str]:
    ids: list[str] = []
    for block in (import_report.get("sources") or {}).values():
        if not isinstance(block, dict):
            continue
        for item in block.get("items") or []:
            if item.get("status") == "ok":
                for entry in (item.get("result") or {}).get("processed") or []:
                    if entry.get("id"):
                        ids.append(str(entry["id"]))
                for aid in item.get("processed_ids") or []:
                    ids.append(str(aid))
    return list(dict.fromkeys(ids))


def finalize_import_batch(library_root: Path, *, import_report: Path | dict | None = None, candidate_ids: list[str] | None = None, staging_dir: Path | None = None) -> dict[str, Any]:
    library_root = Path(library_root)
    report_obj = json.loads(Path(import_report).read_text()) if import_report and not isinstance(import_report, dict) else import_report
    ids = list(candidate_ids or (collect_candidate_ids(report_obj) if report_obj else []))
    by_id = {}
    for root in [staging_dir or _staging_root(library_root), library_root / "assets"]:
        if Path(root).is_dir():
            for aid in ids:
                p = Path(root) / aid
                if (p / "manifest.json").is_file():
                    by_id[aid] = p
    summary = {"schema": "motionlib.import_finalize/1", "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "published": [], "quarantined": [], "rejected": [], "missing": [], "idempotent_skips": []}
    for aid in ids:
        path = by_id.get(aid)
        if not path:
            summary["missing"].append(aid)
            continue
        try:
            assessment = assess_asset(path)
            if assessment["decision"] == "publish":
                out = promote_asset(path, library_root=library_root, assessment=assessment)
                (summary["published"] if out.get("promoted") else summary["idempotent_skips"]).append(aid if out.get("promoted") else aid)
                if out.get("promoted"):
                    summary["published"][-1] = {"id": aid, **assessment}
            elif assessment["decision"] == "quarantine":
                dest = quarantine_asset(path, library_root=library_root, assessment=assessment)
                summary["quarantined"].append({"id": aid, "path": str(dest), **assessment})
            else:
                summary["rejected"].append(assessment)
                quarantine_asset(path, library_root=library_root, assessment=assessment)
        except Exception as e:
            summary["rejected"].append({"id": aid, "error": str(e)})
    write_index(library_root)
    summary["counts"] = {k: len(summary[k]) for k in ("published", "quarantined", "rejected", "missing", "idempotent_skips")}
    out_path = library_root / "reports" / "import-finalize-latest.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf8")
    summary["report_path"] = str(out_path)
    return summary