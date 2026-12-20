# MotionLib GitHub Actions

Raw videos are **never** committed. Processing uses temp download + artifacts.

## Workflows

| Workflow | Trigger | Role |
|---|---|---|
| `test.yml` | push / PR | Unit tests on Ubuntu + macOS |
| `process-motion.yml` | `workflow_dispatch` / callable | Fetch video → ingest → artifact `motion-asset-<id>` (no `source.*`) |
| `validate-motion.yml` | PR/push on library + dispatch | Schemas, checksums, anatomical audit, fail-closed acceptance |
| `publish-motion.yml` | `workflow_dispatch` | Copy validated artifact → `library/assets/<id>`, refresh `library/index.json`, tag `motion-<id>` |
| `import-source.yml` | `workflow_dispatch` / callable | Multi-source batch import (CMU/100STYLE/Quaternius/ACCAD/KinemIQ/Meshy/Mixamo); report artifact; no raw commits |
| `update-library-index.yml` | push on manifests / dispatch | Rebuild `library/index.json` + dedup report |
| `wp13-github-e2e.yml` | PR / `goal/wp13-github` / dispatch | WP13 fetch + StoryPipe retrieve proof (no raw video) |
| `source-import-pipeline.yml` | dispatch | Callable E2E import → finalize (CMU subset proof) |

Library bootstrap details: [LIBRARY_BOOTSTRAP.md](LIBRARY_BOOTSTRAP.md). Secrets: `MESHY_API_KEY`, `MESHY_BUDGET_CREDITS`, `OLLAMA_API_KEY` (optional semantic).

## Temp video inputs

1. **Signed HTTPS URL** — `video_url` input (https only, ≤256 MiB).
2. **Workflow artifact** — upload `input.mp4` as an artifact, pass `artifact_name`.

Neither path writes the raw file into git history.

## Publish safety

- Concurrency group `publish-motion-library` serializes index writes.
- Duplicate `id` with different `motion.json` digest is refused.
- Identical digest → idempotent skip.
- Commits include `[skip publish]` trailer (documentation; path filters limit loops).
- Acceptance **FAIL** blocks publish.

## Agent access (no full clone)

```bash
# Catalog
curl -fsSL https://raw.githubusercontent.com/iamthamanic/motion-lib/main/library/index.json

# Single asset file
curl -fsSL https://raw.githubusercontent.com/iamthamanic/motion-lib/main/library/assets/<id>/motion.json

# CLI against a checkout or sparse tree (default search = TECHNICALLY_VALIDATED)
motionlib catalog search winken --limit 5
motionlib catalog search winken --production   # PRODUCTION_READY only (may be empty)
motionlib catalog show 00000000000a
motionlib validate <id>   # against MOTIONLIB_HOME library
```

Agent copy-paste runbook: [AGENT_RUNBOOK.md](AGENT_RUNBOOK.md).

Sparse clone example:

```bash
git clone --filter=blob:none --sparse https://github.com/iamthamanic/motion-lib.git
cd motion-lib
git sparse-checkout set library motionlib
```
