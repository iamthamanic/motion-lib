# WP10 — Complete motion library

**Branch:** `goal/wp10-complete` (worktree `/tmp/motion-lib-wp10`)  
**Base:** `goal/wp09-integration` @ `c957339`  
**Status:** IN PROGRESS (long-running ingest)

## Scope

Process all **autonomously accessible** motions from:

| Source | License | Autonomous access |
|---|---|---|
| CMU | CMU-MOCAP | GitHub mirror `una-dinosauria/cmu-mocap` |
| ACCAD | ACCAD-OMP | `accad.osu.edu` BVH zip scrape |
| Quaternius UAL1 | Quaternius-CC0 | glTF mirror + optional FBX mirror |
| 100STYLE | 100STYLE | Zenodo record `8127870` (`100STYLE.zip`) |

## SKIPPED (documented)

| Source | Reason |
|---|---|
| Mixamo | Policy — already-downloaded FBX only (`private/mixamo/`) |
| Meshy | Policy — `MESHY_BUDGET_CREDITS=0` / no API key |
| KinemIQ | itch.io interactive download gate |
| Quaternius UAL2 | itch.io name-your-price / session gate |

Evidence: `library/reports/import-*-wp10-skipped.json`

## Pipeline

Per clip: `motionlib import-source` → `motionlib import-finalize` → `motionlib dedup-scan` → `motionlib catalog build`.

- Staging: `library/_import_staging/assets/` (gitignored)
- Quarantine: `library/_quarantine/` (rejected / license-blocked)
- Published: `library/assets/<id>/` (no `source.*` blobs in catalog)

## Orphan catalog fix

Committed `library/index.json` was rebuilt from manifests (**393** assets, schema v2). Prior duplicate rows (~872 lines for 393 IDs) removed — **no index rows without `motion.json`**.

## Orchestration

```bash
./scripts/wp10_ingest_all.sh          # full batch (sources + finalize + dedup + index)
python scripts/wp10_summary.py        # aggregate reports → wp10-summary.json
```

## Provenance / license

All connectors attach `Provenance` + `license_gate` classification before publish. Unclear licenses → quarantine (not in public catalog).

## Evidence paths

| Artifact | Path |
|---|---|
| WP10 summary | `library/reports/wp10-summary.json` |
| Per-source import | `library/reports/import-{source}-wp10.json` |
| Finalize | `library/reports/import-finalize-latest.json` |
| Dedup | `library/reports/dedup-wp10.json` |
| Ingest log | `library/reports/wp10-ingest-all.log` |

Update counts in `STATE.md` after ingest completes.