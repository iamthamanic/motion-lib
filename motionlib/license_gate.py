"""License classification, provenance records, and quarantine.

Purpose: hard split public vs private; unclear licenses never auto-publish.
Location: motionlib/license_gate.py
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

KNOWN_LICENSES = {
    "CC0-1.0": {"commercial_ok": True, "redistribute_ok": True, "attribution_required": False, "publish": "public"},
    "CC-BY-4.0": {"commercial_ok": True, "redistribute_ok": True, "attribution_required": True, "publish": "public"},
    "CC-BY-3.0": {"commercial_ok": True, "redistribute_ok": True, "attribution_required": True, "publish": "public"},
    "CC-BY-SA-4.0": {"commercial_ok": True, "redistribute_ok": True, "attribution_required": True, "publish": "public"},
    "CC-BY-NC-4.0": {"commercial_ok": False, "redistribute_ok": True, "attribution_required": True, "publish": "private"},
    "CMU-MOCAP": {
        "commercial_ok": True, "redistribute_ok": True, "attribution_required": True, "publish": "public",
        "note": "Credit CMU Graphics Lab Motion Capture Database",
    },
    "ACCAD-OMP": {
        "commercial_ok": True, "redistribute_ok": True, "attribution_required": True, "publish": "public",
        "note": "ACCAD Open Motion Project — credit required",
    },
    "100STYLE": {
        "commercial_ok": True, "redistribute_ok": True, "attribution_required": True, "publish": "public",
        "note": "100STYLE dataset — credit Ian Mason / authors",
    },
    "Quaternius-CC0": {"commercial_ok": True, "redistribute_ok": True, "attribution_required": False, "publish": "public"},
    "KinemIQ-Free": {"commercial_ok": True, "redistribute_ok": True, "attribution_required": True, "publish": "public"},
    "Meshy-API": {
        "commercial_ok": False, "redistribute_ok": False, "attribution_required": True, "publish": "private",
        "note": "Meshy API output — follow Meshy Terms; default private archive",
    },
    "Mixamo-Restricted": {
        "commercial_ok": True, "redistribute_ok": False, "attribution_required": True, "publish": "private",
        "note": "Mixamo FBX — no redistribution of raw/derived packs; private only",
    },
    "unreviewed": {"commercial_ok": False, "redistribute_ok": False, "attribution_required": True, "publish": "quarantine"},
    "unknown": {"commercial_ok": False, "redistribute_ok": False, "attribution_required": True, "publish": "quarantine"},
}


@dataclass
class Provenance:
    source: str
    original_id: str
    license: str
    author: str = ""
    attribution: str = ""
    download_date: str = field(default_factory=lambda: datetime.now(timezone.utc).strftime("%Y-%m-%d"))
    checksum: str = ""
    commercial_ok: bool = False
    redistribute_ok: bool = False
    publish_status: str = "quarantine"
    note: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        extra = d.pop("extra") or {}
        d.update(extra)
        return d


def classify(license_id: str) -> dict[str, Any]:
    key = (license_id or "unknown").strip()
    info = KNOWN_LICENSES.get(key) or KNOWN_LICENSES["unknown"]
    return {"license": key if key in KNOWN_LICENSES else "unknown", **info}


def build_provenance(*, source: str, original_id: str, license: str, author: str = "",
                     attribution: str = "", checksum: str = "", **extra: Any) -> Provenance:
    info = classify(license)
    status = info.get("publish", "quarantine")
    if info["license"] == "unknown" or status == "quarantine":
        status = "quarantine"
    return Provenance(
        source=source, original_id=original_id,
        license=info["license"] if info["license"] != "unknown" else (license or "unknown"),
        author=author, attribution=attribution or info.get("note", ""), checksum=checksum,
        commercial_ok=bool(info.get("commercial_ok")), redistribute_ok=bool(info.get("redistribute_ok")),
        publish_status=status, note=str(info.get("note") or ""), extra=extra,
    )


def gate_for_publish(provenance: Provenance | dict) -> dict[str, Any]:
    p = provenance if isinstance(provenance, dict) else provenance.to_dict()
    status = p.get("publish_status") or classify(p.get("license", "unknown")).get("publish")
    if status == "public" and p.get("redistribute_ok"):
        return {"allow_public": True, "allow_private": True, "status": "public"}
    if status == "private":
        return {"allow_public": False, "allow_private": True, "status": "private",
                "reason": p.get("note") or "license forbids public redistribution"}
    return {"allow_public": False, "allow_private": False, "status": "quarantine",
            "reason": "unclear or unreviewed license"}
