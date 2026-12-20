"""Catalog vs local library roots for MotionLib Studio.

Git ``library/`` (index.json + assets/) is the published motion catalog DB.
``~/.motionlib/library`` is the optional local upload sandbox (Studio ingest).
"""

from __future__ import annotations

import os
from pathlib import Path

from .capture import HOME

_PKG = Path(__file__).resolve().parent


def find_repo_root() -> Path | None:
    p = _PKG.parent
    for _ in range(8):
        if (p / "pyproject.toml").is_file() and (p / "library").is_dir():
            return p
        if p.parent == p:
            break
        p = p.parent
    return None


REPO_ROOT = find_repo_root()


def catalog_root() -> Path:
    raw = os.environ.get("MOTIONLIB_CATALOG_ROOT", "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    if REPO_ROOT is not None:
        return (REPO_ROOT / "library").resolve()
    return Path("library").resolve()


def local_library() -> Path:
    """Sandbox for Studio uploads and private captures (not the Git catalog)."""
    return (HOME / "library").resolve()


def catalog_assets_dir() -> Path:
    return catalog_root() / "assets"


def catalog_index_path() -> Path:
    return catalog_root() / "index.json"


def resolve_motion_dir(motion_id: str) -> Path:
    if not motion_id or len(motion_id) != 12:
        raise ValueError("Unbekannte Motion")
    for base in (catalog_assets_dir(), local_library()):
        if not base.is_dir():
            continue
        d = base / motion_id
        if (d / "manifest.json").is_file():
            return d
    raise ValueError("Unbekannte Motion")


def manifest_paths_newest_first() -> list[Path]:
    """All manifests: catalog assets first, then local-only uploads."""
    seen: set[str] = set()
    out: list[Path] = []
    for base in (catalog_assets_dir(), local_library()):
        if not base.is_dir():
            continue
        for fp in sorted(base.glob("*/manifest.json"), key=lambda p: p.stat().st_mtime, reverse=True):
            mid = fp.parent.name
            if mid in seen:
                continue
            seen.add(mid)
            out.append(fp)
    return out