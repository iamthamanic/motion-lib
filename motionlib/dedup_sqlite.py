"""Incremental SQLite dedupe index (WP10-PERF).

Replaces per-file full-library scan with O(1) lookups and atomic register.
Location: motionlib/dedup_sqlite.py
"""

from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .dedup import find_duplicate, motion_signature, scan_library

_SCHEMA = """
CREATE TABLE IF NOT EXISTS assets (
  id TEXT PRIMARY KEY,
  source_sha256 TEXT,
  motion_sig TEXT,
  frames INTEGER,
  fps REAL,
  title TEXT,
  license TEXT,
  family_id TEXT,
  registered_at TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_source_sha ON assets(source_sha256);
CREATE INDEX IF NOT EXISTS idx_motion_sig ON assets(motion_sig);
CREATE TABLE IF NOT EXISTS meta (
  key TEXT PRIMARY KEY,
  value TEXT
);
"""


class DedupSqliteIndex:
    def __init__(self, conn: sqlite3.Connection, *, library_root: Path):
        self._conn = conn
        self._library_root = Path(library_root)
        self._lock = threading.Lock()
        conn.executescript(_SCHEMA)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")

    @classmethod
    def for_library(cls, library_root: Path, *, db_name: str = "_dedup.sqlite") -> DedupSqliteIndex:
        library_root = Path(library_root)
        library_root.mkdir(parents=True, exist_ok=True)
        db_path = library_root / db_name
        conn = sqlite3.connect(str(db_path), check_same_thread=False, timeout=60.0)
        inst = cls(conn, library_root=library_root)
        if not inst.is_bootstrapped():
            inst.bootstrap_from_library()
        return inst

    def is_bootstrapped(self) -> bool:
        row = self._conn.execute(
            "SELECT value FROM meta WHERE key='bootstrapped'"
        ).fetchone()
        return row is not None and row[0] == "1"

    def _mark_bootstrapped(self) -> None:
        self._conn.execute(
            "INSERT OR REPLACE INTO meta(key,value) VALUES('bootstrapped','1')"
        )
        self._conn.commit()

    def bootstrap_from_library(self) -> int:
        """One-time full scan to populate SQLite (replaces hot-path rescans)."""
        snap = scan_library(self._library_root)
        n = 0
        with self._lock:
            for e in snap.get("entries") or []:
                self._insert_row(e, commit=False)
                n += 1
            self._mark_bootstrapped()
            self._conn.commit()
        return n

    def _insert_row(self, e: dict[str, Any], *, commit: bool = True) -> None:
        self._conn.execute(
            """INSERT OR REPLACE INTO assets
               (id, source_sha256, motion_sig, frames, fps, title, license, family_id)
               VALUES (?,?,?,?,?,?,?,?)""",
            (
                e.get("id"),
                e.get("source_sha256"),
                e.get("motion_sig"),
                e.get("frames"),
                e.get("fps"),
                e.get("title"),
                (e.get("license") or ""),
                e.get("family_id"),
            ),
        )
        if commit:
            self._conn.commit()

    def register_asset(
        self,
        *,
        asset_id: str,
        source_sha256: str | None,
        motion: dict | None,
        manifest: dict[str, Any],
    ) -> None:
        sig = motion_signature(motion) if motion else None
        prov = manifest.get("provenance") or {}
        row = {
            "id": asset_id,
            "source_sha256": source_sha256 or (manifest.get("source") or {}).get("sha256"),
            "motion_sig": sig,
            "frames": manifest.get("frames"),
            "fps": manifest.get("fps"),
            "title": manifest.get("title"),
            "license": manifest.get("license"),
            "family_id": prov.get("family_id"),
        }
        with self._lock:
            self._insert_row(row)

    def find_duplicate(
        self,
        *,
        source_sha256: str | None,
        motion: dict | None,
    ) -> dict[str, Any] | None:
        if source_sha256:
            row = self._conn.execute(
                "SELECT id, title, source_sha256, motion_sig, frames, fps, license, family_id "
                "FROM assets WHERE source_sha256=? LIMIT 1",
                (source_sha256,),
            ).fetchone()
            if row:
                return self._row_to_hit(row, match="identical_file")
        if motion:
            sig = motion_signature(motion)
            row = self._conn.execute(
                "SELECT id, title, source_sha256, motion_sig, frames, fps, license, family_id "
                "FROM assets WHERE motion_sig=? LIMIT 1",
                (sig,),
            ).fetchone()
            if row:
                return self._row_to_hit(row, match="motion_signature", motion_sig=sig)
        return None

    @staticmethod
    def _row_to_hit(row: tuple, *, match: str, motion_sig: str | None = None) -> dict[str, Any]:
        return {
            "id": row[0],
            "title": row[1],
            "source_sha256": row[2],
            "motion_sig": row[3],
            "frames": row[4],
            "fps": row[5],
            "license": row[6],
            "family_id": row[7],
            "match": match,
            **({"motion_sig": motion_sig} if motion_sig else {}),
        }

    def snapshot_dict(self) -> dict[str, Any]:
        """Compatibility wrapper for legacy find_duplicate (tests / dedup-scan)."""
        entries = []
        for row in self._conn.execute(
            "SELECT id, title, source_sha256, motion_sig, frames, fps, license, family_id FROM assets"
        ):
            entries.append(
                {
                    "id": row[0],
                    "title": row[1],
                    "source_sha256": row[2],
                    "motion_sig": row[3],
                    "frames": row[4],
                    "fps": row[5],
                    "license": row[6],
                    "family_id": row[7],
                }
            )
        return {"schema": "motionlib.dedup/1", "count": len(entries), "entries": entries}

    def close(self) -> None:
        self._conn.close()


def open_dedup_index(library_root: Path) -> DedupSqliteIndex:
    return DedupSqliteIndex.for_library(library_root)