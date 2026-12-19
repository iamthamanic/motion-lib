"""Lawful remote fetch helpers (Zenodo, ACCAD, itch mirrors, archives).

Purpose: bootstrap connector caches without committing raw blobs to git.
Location: motionlib/sources/remote.py
"""

from __future__ import annotations

import json
import re
import shutil
import urllib.request
import zipfile
from pathlib import Path

USER_AGENT = "MotionLibBootstrap/1.0"


def download_file(
    url: str,
    dest: Path,
    *,
    max_bytes: int = 4 * 1024**3,
    timeout: int = 600,
) -> Path:
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file() and dest.stat().st_size > 0:
        return dest
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r, dest.open("wb") as f:
        got = 0
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            got += len(chunk)
            if got > max_bytes:
                raise ValueError(f"download exceeds max_bytes={max_bytes}: {url}")
            f.write(chunk)
    return dest


def extract_zip(archive: Path, dest_dir: Path, *, marker: str | None = None) -> Path:
    dest_dir = Path(dest_dir)
    done = dest_dir / (marker or ".extracted")
    if done.is_file():
        return dest_dir
    dest_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive, "r") as zf:
        zf.extractall(dest_dir)
    done.write_text(f"from {archive.name}\n", encoding="utf8")
    return dest_dir


def zenodo_file_url(record_id: str, filename: str) -> str:
    return f"https://zenodo.org/api/records/{record_id}/files/{filename}/content"


def fetch_zenodo_zip(record_id: str, filename: str, cache_dir: Path) -> Path:
    cache_dir = Path(cache_dir)
    archives = cache_dir / "_archives"
    archives.mkdir(parents=True, exist_ok=True)
    archive = archives / filename
    if not archive.is_file():
        download_file(zenodo_file_url(record_id, filename), archive)
    root = cache_dir / "extracted"
    return extract_zip(archive, root, marker=f".{filename}.extracted")


def scrape_accad_bvh_zips(page_url: str) -> list[tuple[str, str]]:
    req = urllib.request.Request(page_url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=120) as r:
        html = r.read().decode("utf8", errors="replace")
    base = "https://accad.osu.edu"
    out: list[tuple[str, str]] = []
    for m in re.finditer(r'href="(/sites/accad\.osu\.edu/files/[^"]+_bvh\.zip)"', html, re.I):
        rel = m.group(1)
        name = Path(rel).name
        out.append((name, base + rel))
    return out


def fetch_accad_bvh_archives(cache_dir: Path) -> list[str]:
    page = "https://accad.osu.edu/research/motion-lab/mocap-system-and-data"
    notes: list[str] = []
    archives_dir = Path(cache_dir) / "_archives"
    archives_dir.mkdir(parents=True, exist_ok=True)
    for name, url in scrape_accad_bvh_zips(page):
        dest = archives_dir / name
        if not dest.is_file():
            download_file(url, dest, max_bytes=256 * 1024**2)
            notes.append(f"downloaded {name}")
        sub = Path(cache_dir) / Path(name).stem
        extract_zip(dest, sub, marker=".extracted")
    return notes


def fetch_quaternius_ual1_mirror(cache_dir: Path) -> Path:
    """CC0 mirror of UAL1 Standard (primary distribution: itch.io)."""
    root = Path(cache_dir)
    root.mkdir(parents=True, exist_ok=True)
    dest = root / "universal-animation-library" / "UAL1_Standard.fbx"
    if dest.is_file():
        return dest
    url = (
        "https://raw.githubusercontent.com/IAFahim/"
        "quaternius.universalAnimationLibrary.standard/main/UAL1_Standard.fbx"
    )
    download_file(url, dest, max_bytes=64 * 1024**2)
    (root / "universal-animation-library" / "PROVENANCE.txt").write_text(
        "Primary: https://quaternius.itch.io/universal-animation-library (CC0 Standard)\n"
        f"Mirror: {url}\n",
        encoding="utf8",
    )
    return dest


def itch_download_blocked_reason() -> str:
    return (
        "itch.io returns an interactive download gate (HTML) without a completed "
        "purchase/session; automated fetch attempted via download_url + CSRF + purchase POST."
    )