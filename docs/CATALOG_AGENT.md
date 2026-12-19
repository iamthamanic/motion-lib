# Agent-ready motion catalog (WP04)

## Index

- Path: `library/index.json`
- Schema: `motionlib.library.index/2`
- Build: `motionlib catalog build library` (runs on import finalize, publish, CI `update-library-index.yml`)

Each asset row includes stable `id`, `quality_status`, license/provenance, previews, and geometric **enrichment** (phases, key poses, start/end pose, body regions, hands, root motion, intensity, loop/mirror heuristics).

## Search defaults

**Production search excludes unvalidated assets:** `motionlib catalog search` returns only `quality_status == PRODUCTION_READY`. Use `--all` for the full catalog, or `--quality TECHNICALLY_VALIDATED` for validated imports.

## CLI

```bash
motionlib catalog search "walk" --all --locomotion --min-duration 1 --region lower_body
motionlib catalog search --filter-json filters.json
```

`filters.json` matches `motionlib.catalog.CatalogFilter` fields (`min_intensity`, `has_hands`, `loopable`, etc.).

## Python API

```python
from pathlib import Path
from motionlib.catalog import CatalogFilter, load_index, search_index, search_assets

idx = load_index(Path("library/index.json"))
hits = search_index(
    idx,
    "winken",
    filters=CatalogFilter(has_hands=True, in_place=True),
    production_only=False,
)
```

## Enrichment source

Local FK on `motion.json` (`motionlib.catalog_enrich`); optional LLM semantic fields come from `manifest.semantic` when present (Ollama Cloud during import), never overriding QA metrics.