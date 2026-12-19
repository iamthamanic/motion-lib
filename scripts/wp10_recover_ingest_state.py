#!/usr/bin/env python3
"""Rebuild _ingest_state.json from published + staging manifests (resume after interrupt)."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "library"


def scan(source: str) -> dict[str, dict]:
    done: dict[str, dict] = {}
    for base in (LIB / "assets", LIB / "_import_staging" / "assets"):
        if not base.is_dir():
            continue
        for mpath in base.glob("*/manifest.json"):
            man = json.loads(mpath.read_text(encoding="utf8"))
            prov = man.get("provenance") or {}
            if (prov.get("source") or "").casefold() != source.casefold():
                continue
            chk = prov.get("checksum") or ""
            if not chk:
                continue
            oid = prov.get("original_id") or man.get("id", mpath.parent.name)
            entry = done.setdefault(
                chk,
                {"original_id": oid, "assets": []},
            )
            aid = man.get("id") or mpath.parent.name
            if aid not in entry["assets"]:
                entry["assets"].append(aid)
    return done


def main() -> None:
    for source in ("100style", "cmu", "accad", "quaternius"):
        done = scan(source)
        if not done:
            print(source, "no checksums found")
            continue
        state = {"done": done, "failed": {}}
        out = LIB / "_inbox" / source / "_ingest_state.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(state, indent=2) + "\n", encoding="utf8")
        print(source, "recovered", len(done), "checksums ->", out)


if __name__ == "__main__":
    main()