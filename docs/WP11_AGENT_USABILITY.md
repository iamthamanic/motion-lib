# WP11 — Agent usability (catalog quality + search paths)

**Goal:** Agents can discover and load motions for two **separated** purposes without lowering mono/multicam/synth thresholds or faking artistic approval.

## Quality statuses (evidence-based)

| Status | Use | How assigned |
|--------|-----|----------------|
| `TECHNICALLY_VALIDATED` | **Development** — IK/FK/retargeting/regression references | `technical_checks()` pass on `validation.json` (jumps, floor, FK error); rig imports use measured acceptance with GT metrics `NOT_APPLICABLE` |
| `PENDING_VISUAL_APPROVAL` | **Series queue** — awaits human artistic sign-off | Tech + acceptance pass, `publication.visual_review_required: true`, **not** `visual_approved` |
| `PRODUCTION_READY` | **Series production** | Acceptance `PASS` **and** `publication.visual_approved: true` (never simulated) |
| `FAIL` | Exclude from both paths | Technical or acceptance failure |

Recompute library-wide (no threshold edits):

```bash
.venv/bin/python scripts/wp11_quality_audit.py library --write
```

Report: `library/reports/wp11-quality-audit.json`

## Agent search paths

### Development (`TECHNICALLY_VALIDATED`) — CLI default

```bash
motionlib catalog search "walk" --region lower_body --max-intensity 2
# equivalent:
motionlib catalog search "walk" --dev --region lower_body --max-intensity 2
motionlib catalog search "walk" --quality TECHNICALLY_VALIDATED --region lower_body
```

Python (API still defaults `production_only=True` — set filters explicitly for dev):

```python
from pathlib import Path
from motionlib.catalog import CatalogFilter, load_index, search_index
idx = load_index(Path("library/index.json"))
hits = search_index(
    idx,
    "wave",
    filters=CatalogFilter(
        quality_status=["TECHNICALLY_VALIDATED"],
        body_regions=["hands"],
        production_only=False,
    ),
)
```

### Series production (`PRODUCTION_READY` only)

```bash
motionlib catalog search "gesture" --production
motionlib catalog stats
```

When `PRODUCTION_READY` count is **0**, `--production` correctly returns empty — do not downgrade gates.  
CLI **without** `--production` uses the development path so agents see `TECHNICALLY_VALIDATED` assets (see [`AGENT_RUNBOOK.md`](AGENT_RUNBOOK.md)).

## Index integrity

`library/index.json` is rebuilt with `dedupe_index` + `assert_index_valid` on `catalog build` / WP11 audit. One row per on-disk asset id; `count` must match `len(assets)`.

## Limitations

- **No `PRODUCTION_READY` motions** until a human sets `visual_approved` on a vetted asset (Katulu and similar remain outside catalog or pending).
- Legacy `needs_review` on imports is **not** treated as artistic approval; clean technical validation → `TECHNICALLY_VALIDATED`.
- Global mono benchmark (53.80 mm) remains **FAIL**; WP11 does not change WP08 mono optimization or acceptance targets.

## Tests

```bash
.venv/bin/python -m unittest test_wp11_agent_usability test_catalog_index_integrity test_quality_gates -q
```