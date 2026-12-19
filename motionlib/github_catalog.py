"""Fetch published motion library assets from GitHub (WP13).

Agents retrieve catalog index + sparse asset packages via raw.githubusercontent.com
without cloning the full repo. No source video paths are published or fetched.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

from .core import digest, file_digests, read, validate

DEFAULT_REPO = "iamthamanic/motion-lib"
_LIBRARY_PREFIX = "library/"
_ASSET_ID = re.compile(r"^[0-9a-f]{12}$")
_FORBIDDEN_PUBLISH = re.compile(r"^source\.", re.I)


class GitHubCatalogError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def raw_content_url(repo: str, ref: str, repo_path: str) -> str:
    path = repo_path.lstrip("/")
    return f"https://raw.githubusercontent.com/{repo}/{ref}/{path}"


FetchBytes = Callable[[str], bytes]


def _http_fetch(url: str, *, max_bytes: int = 64 * 1024**2) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "MotionLib-WP13/1.0"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = resp.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise GitHubCatalogError("TOO_LARGE", f"Response exceeded {max_bytes} bytes: {url}")
    return data


def _local_fetch_factory(root: Path) -> FetchBytes:
    root = root.resolve()

    def _fetch(path: str) -> bytes:
        rel = path.lstrip("/")
        p = root / rel
        if not p.is_file():
            raise GitHubCatalogError("NOT_FOUND", f"Missing local mirror file: {p}")
        return p.read_bytes()

    return _fetch


def publishable_file_names(manifest: dict[str, Any]) -> list[str]:
    """Files safe to publish/fetch: manifest-listed payloads, never source.*."""
    names: set[str] = {"manifest.json", "motion.json", "validation.json"}
    for name in (manifest.get("files") or {}):
        if _FORBIDDEN_PUBLISH.match(name):
            continue
        if name.startswith("."):
            continue
        names.add(name)
    ref = manifest.get("reference_files") or []
    if isinstance(ref, list):
        for r in ref:
            if isinstance(r, str) and not _FORBIDDEN_PUBLISH.match(r):
                names.add(r)
    return sorted(names)


class GitHubCatalogClient:
    def __init__(
        self,
        *,
        repo: str = DEFAULT_REPO,
        ref: str = "main",
        local_root: Path | None = None,
        fetch_bytes: FetchBytes | None = None,
    ):
        self.repo = repo
        self.ref = ref
        if fetch_bytes is not None:
            self._fetch_bytes = fetch_bytes
        elif local_root is not None:
            self._fetch_bytes = _local_fetch_factory(local_root)
        else:

            def _fetch(repo_path: str) -> bytes:
                return _http_fetch(raw_content_url(repo, ref, repo_path))

            self._fetch_bytes = _fetch

    def fetch_index(self) -> dict[str, Any]:
        text = self._fetch_bytes(f"{_LIBRARY_PREFIX}index.json").decode("utf8")
        idx = json.loads(text)
        if idx.get("schema") not in ("motionlib.library.index/1", "motionlib.library.index/2"):
            raise GitHubCatalogError("BAD_INDEX", f"Unexpected index schema: {idx.get('schema')!r}")
        return idx

    def catalog_row(self, motion_id: str, *, index: dict[str, Any] | None = None) -> dict[str, Any]:
        if not _ASSET_ID.fullmatch(motion_id):
            raise GitHubCatalogError("INVALID_ID", f"Invalid motion id: {motion_id!r}")
        idx = index or self.fetch_index()
        for row in idx.get("assets") or []:
            if row.get("id") == motion_id:
                return row
        raise GitHubCatalogError("NOT_IN_CATALOG", f"Motion {motion_id} not in remote index")

    def fetch_asset(
        self,
        motion_id: str,
        dest_dir: Path,
        *,
        index: dict[str, Any] | None = None,
        skip_existing: bool = True,
    ) -> dict[str, Any]:
        """Download published package files into dest_dir; verify checksums."""
        dest_dir = Path(dest_dir)
        if dest_dir.name != motion_id:
            dest_dir = dest_dir / motion_id
        dest_dir.mkdir(parents=True, exist_ok=True)

        if skip_existing and (dest_dir / "manifest.json").is_file():
            try:
                validate(dest_dir)
                return {
                    "motion_id": motion_id,
                    "path": str(dest_dir),
                    "idempotent": True,
                    "files": list((read(dest_dir / "manifest.json")).get("files") or {}),
                }
            except ValueError:
                pass

        manifest_path = f"{_LIBRARY_PREFIX}assets/{motion_id}/manifest.json"
        manifest = json.loads(self._fetch_bytes(manifest_path).decode("utf8"))
        expected_files = publishable_file_names(manifest)
        if any(_FORBIDDEN_PUBLISH.match(n) for n in expected_files):
            raise GitHubCatalogError("SOURCE_BLOCKED", "Manifest lists forbidden source media")

        downloaded: list[str] = []
        for name in expected_files:
            rel = f"{_LIBRARY_PREFIX}assets/{motion_id}/{name}"
            data = self._fetch_bytes(rel)
            dest = dest_dir / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            downloaded.append(name)

        man = read(dest_dir / "manifest.json")
        on_disk = file_digests(dest_dir)
        expected = man.get("files") or {}
        for fname, sha in expected.items():
            if fname not in on_disk:
                continue
            if on_disk[fname] != sha:
                raise GitHubCatalogError(
                    "CHECKSUM_MISMATCH",
                    f"{motion_id}/{fname}: expected {sha}, got {on_disk[fname]}",
                )
        validate(dest_dir)
        motion_sha = digest(dest_dir / "motion.json")
        return {
            "motion_id": motion_id,
            "path": str(dest_dir),
            "idempotent": False,
            "files": downloaded,
            "motion_sha256": motion_sha,
            "version": man.get("version"),
            "quality_status": (man.get("quality") or {}).get("status"),
        }


def fetch_published_asset(
    motion_id: str,
    dest_library: Path,
    *,
    repo: str = DEFAULT_REPO,
    ref: str = "main",
    local_root: Path | None = None,
    skip_existing: bool = True,
) -> dict[str, Any]:
    """Convenience: fetch into dest_library/assets/<id>."""
    client = GitHubCatalogClient(repo=repo, ref=ref, local_root=local_root)
    assets = Path(dest_library) / "assets"
    return client.fetch_asset(motion_id, assets, skip_existing=skip_existing)


def fetch_index(
    *,
    repo: str = DEFAULT_REPO,
    ref: str = "main",
    local_root: Path | None = None,
) -> dict[str, Any]:
    return GitHubCatalogClient(repo=repo, ref=ref, local_root=local_root).fetch_index()