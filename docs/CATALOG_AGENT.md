# Agent-ready motion catalog (WP04 / G4)

## Index

- Path: `library/index.json`
- Schema: `motionlib.library.index/2`
- Build: `motionlib catalog build library` (runs on import finalize, publish, CI `update-library-index.yml`)

Each asset row includes stable `id`, `quality_status`, license/provenance, previews, and geometric **enrichment** (phases, key poses, start/end pose, body regions, hands, root motion, intensity, loop/mirror heuristics).

## Search defaults (CLI vs API)

| Surface | Default | Notes |
|---|---|---|
| **`motionlib catalog search`** | `TECHNICALLY_VALIDATED` (dev path) | Agent-usable; does not hide the validated library |
| **`--production`** | `PRODUCTION_READY` only | Empty until human `visual_approved` — correct gate |
| **`--series`** | `SERIES_CANDIDATE` | Acceptance PASS, awaiting visual |
| **`--all`** | No quality filter | Includes FAIL / pending |
| **Python `search_index(..., production_only=True)`** | `PRODUCTION_READY` | Unchanged API; pass `CatalogFilter(quality_status=[…], production_only=False)` for dev |

Copy-paste verified commands: [`AGENT_RUNBOOK.md`](AGENT_RUNBOOK.md). Quality lifecycle: [`WP11_AGENT_USABILITY.md`](WP11_AGENT_USABILITY.md).

## CLI

```bash
motionlib catalog stats
motionlib catalog search "walk" --limit 5
motionlib catalog search "walk" --dev --region lower_body --min-duration 1
motionlib catalog search "gesture" --production
motionlib catalog search --filter-json filters.json
motionlib catalog show 00000000000a
```

`filters.json` matches `motionlib.catalog.CatalogFilter` fields (`min_intensity`, `has_hands`, `loopable`, etc.).

## Python API

```python
from pathlib import Path
from motionlib.catalog import CatalogFilter, load_index, search_index

idx = load_index(Path("library/index.json"))
hits = search_index(
    idx,
    "winken",
    filters=CatalogFilter(
        quality_status=["TECHNICALLY_VALIDATED"],
        has_hands=True,
        in_place=True,
        production_only=False,
    ),
)
```

## Enrichment source

Local FK on `motion.json` (`motionlib.catalog_enrich`); optional LLM semantic fields come from `manifest.semantic` when present (Ollama Cloud during import), never overriding QA metrics.
