# Motion Library Bootstrap

Automates **lawful** multi-source import into full MotionLib assets (not download-only).

Issues: [#6](https://github.com/iamthamanic/motion-lib/issues/6) importers · [#7](https://github.com/iamthamanic/motion-lib/issues/7) sources · [#8](https://github.com/iamthamanic/motion-lib/issues/8) Ollama Cloud + CI

## CLI

```bash
source .venv/bin/activate
motionlib doctor                          # shows ollama_cloud + library_sources
motionlib extract-clips path/to/file.bvh  # multi-clip discovery
motionlib import-source cmu --max-files 3 --dry-run
motionlib import-source quaternius --cache library/_inbox
motionlib import-source all --report library/reports/import-latest.json
motionlib dedup-scan library
motionlib license-gate CC-BY-4.0
motionlib catalog build library
```

## Sources

| Source | Connector | Default license | How to supply data |
|---|---|---|---|
| CMU | `cmu` | CMU-MOCAP | Auto: GitHub mirror `una-dinosauria/cmu-mocap` BVH (no CMU site crawl) |
| 100STYLE | `100style` | 100STYLE | Auto: Zenodo record `8127870` (`100STYLE.zip`); optional local `frame_cuts.json` |
| Quaternius UAL 1/2 | `quaternius` | Quaternius-CC0 | Auto: UAL1 glTF CC0 mirror (see `motionlib/sources/quaternius.py`); UAL2 itch gated → manual inbox |
| ACCAD | `accad` | ACCAD-OMP | Auto: BVH zips from `accad.osu.edu` Open Motion page; optional `metadata.json` |
| KinemIQ | `kinemiq` | KinemIQ-Free | Manual inbox (itch direct-download gate); overlaps flagged for dedup |
| Meshy | `meshy` | Meshy-API (private) | `MESHY_API_KEY` + `MESHY_BUDGET_CREDITS` (fail-closed at 0) |
| Mixamo | `mixamo` | Mixamo-Restricted (private) | Already-downloaded FBX only under `private/mixamo/` |

## Secrets (GitHub Actions)

| Secret | Required for |
|---|---|
| `MESHY_API_KEY` | Meshy discovery / paid export |
| `MESHY_BUDGET_CREDITS` | Explicit paid API budget (default 0) |
| `OLLAMA_API_KEY` | Cloud semantic tagging (`glm-5.3-flash`, QA `deepseek-v4.1-flash`) |

Without secrets, connectors still run in **discover/dry-run** and write honest reports (`blocked_reason`, `secrets_needed`).

## Pipeline (per clip)

Source resolve → license/provenance → integrity → extract all clips → bone map → normalize → FPS → contacts/QA → StoryPipe hook → optional Ollama Cloud semantic → dedup → store asset → update index.

Raw inputs stay in `library/_inbox/` (gitignored). Published packages live under `library/assets/<id>/` without `source.*`.

## Workflows

| Workflow | Role |
|---|---|
| `import-source.yml` | Batch import (artifact reports; no raw commits) |
| `update-library-index.yml` | Rebuild `library/index.json` + dedup report |
| `process-motion.yml` / `validate-motion.yml` / `publish-motion.yml` | Existing production-readiness pipelines (integrate, do not replace) |

## License / quarantine

Unclear licenses → `publication.visibility=quarantine` (not publishable). Mixamo + Meshy default **private**. See `motionlib/license_gate.py`.

## Honesty

Reports under `library/reports/` list available / downloaded / clips / processed / duplicates / license-blocked / tech-failed / publishable. No placeholder completeness claims when credentials or local packs are missing.
