# WP10-PERF — Motion ingest throughput

## Phase A — CMU halt (controlled)

| Field | Value |
|---|---|
| Paused (UTC) | 2026-12-19T19:35:00Z |
| Ingest checksums | **176 / 2548** |
| Published CMU | **123** |
| Staging | **147** manifests |
| Resume marker | `library/_inbox/cmu/WP10_PERF_RESUME.json` |
| Branch | `goal/wp10-perf` (from `goal/wp10-complete`) |

All importers/supervisors stopped with **SIGTERM**; `wp10_recover_ingest_state.py` re-synced `_ingest_state.json` (flock-safe). **No full re-import.**

## Bottlenecks (profile)

1. **`scan_library()` per source file** — O(catalog) manifest + `motion.json` reads (eliminated → SQLite).
2. **Double `points_to_motion()`** — dedup pass + ingest (fixed → `precomputed_motion`).
3. **Derived interchange** — `motion.glb`, `motion.bvh`, `preview.mp4` per package (optional lean profile).
4. **Sequential batch** — single-process import; threaded pool benchmarked.

Artifacts: `benchmarks/results/wp10-perf/profile-50.json`, `benchmark.json`.

## SQLite dedupe index

- Path: `library/_dedup.sqlite` (WAL, `NORMAL` sync).
- Table `assets`: `id`, `source_sha256`, `motion_sig`, frames/fps/title/license.
- Indexes on `source_sha256`, `motion_sig`.
- One-time `bootstrap_from_library()` then **O(1) lookups** + `register_asset()` after each new package.
- Legacy path for benchmarks: `MOTIONLIB_DEDUP_LEGACY=1` → old `scan_library()`.

## Lean packages (quality preserved)

- `MOTIONLIB_LEAN_IMPORT=1` (default in batch ingest): `skip_derived_interchange` in `write_motion`.
- Manifest `package.profile=lean`; `validate()` requires `motion.json`, `validation.json`, `contacts.json` only.
- Full packages unchanged (`profile=full`).

## Resume (Phase C)

After benchmark sign-off:

```bash
cd /tmp/motion-lib-wp10
.venv/bin/python -m motionlib.cli import-source cmu \
  --cache library/_inbox --library library --workers 12 \
  --report library/reports/import-cmu-wp10.json
```

WP08 mono: **FORBIDDEN.**