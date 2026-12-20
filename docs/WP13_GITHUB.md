# WP13 — GitHub as productive motion library

End-to-end: **Import → Process → Validate → Quality → Catalog → Publish → StoryPipe retrieve**.

## Scope

| Step | Mechanism |
|---|---|
| Import | `motionlib import-source` / `import-source.yml` |
| Process + validate | `process_source_file` / `import-finalize` |
| Quality | `assess_asset`, `classify_quality_status`, acceptance gates |
| Catalog | `library/index.json` v2, `dedup-scan`, integrity tests |
| Publish | `publish-motion.yml`, `import-finalize` batch commit |
| Retrieve | `motionlib/github_catalog.py`, `motionlib catalog fetch` |
| StoryPipe | `retrieve_published_motion()` → `load_motion` + clip mapping |

WP10 **100STYLE** full corpus ingest continues on `goal/wp10-complete`; WP13 proves E2E with a **small lawful subset** (e.g. CMU `max_files=1–2`).

## Agent retrieve (no full clone)

```bash
# Catalog
curl -fsSL https://raw.githubusercontent.com/iamthamanic/motion-lib/main/library/index.json

# CLI sparse fetch (checksum-verified)
motionlib catalog fetch 00000000000a --dest /tmp/motion-cache --ref main

# StoryPipe adapter (fetch on cache miss)
python -c "
from pathlib import Path
from motionlib.storypipe_adapter import retrieve_published_motion, auto_mapping_from_motion
m = retrieve_published_motion('00000000000a', cache_library=Path('/tmp/cache'))
print(auto_mapping_from_motion(m)['schema'])
"
```

Offline / CI proof uses `--local-mirror` / `local_mirror_root` pointing at a git checkout (simulates GitHub raw).

## Publish policy

- **Never** commit or publish `source.*` video files.
- Artifacts: `manifest.json`, `motion.json`, `validation.json`, optional `reference.json`, `preview.mp4`, `hands.json` per manifest `files` map.
- Idempotent publish when `motion.json` digest matches; refuse overwrite on digest conflict.
- Tags: `motion-<id>` on publish workflow.

## Resume + dedupe

- `import-source.yml`: `import-state-<source>` artifact for resume.
- `dedup-scan` after finalize; `finalize_import_batch` idempotent skips.
- `catalog fetch`: `skip_existing=True` when valid package already on disk.

## Verification

| Check | Command |
|---|---|
| Unit tests | `python -m unittest test_wp13_github test_import_finalize test_wp12_storypipe` |
| Local proof | `python scripts/wp13_github_proof.py` → `benchmarks/results/wp13-github/e2e_proof.json` |
| CI | `.github/workflows/wp13-github-e2e.yml` |

## Limitations

- Mono video MPJPE **53.80 mm** remains FAIL; does not block library publish or StoryPipe technical path.
- `PRODUCTION_READY` count may be **0** until visual sign-off; use `catalog search --dev` for `TECHNICALLY_VALIDATED` dev path (WP11).
- Coordinator merge to `main` depends on repo permissions; integration target branch is `goal/wp09-integration`.

## Evidence template

Record in PR body: branch SHA, CI run URLs, `e2e_proof.json` motion_id + `motion_sha256`, StoryPipe mapping key count.