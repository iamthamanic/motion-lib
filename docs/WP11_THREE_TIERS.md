# WP11 — Three usage tiers

| Tier | Status | CLI |
|------|--------|-----|
| Dev | `TECHNICALLY_VALIDATED` | `motionlib catalog search … --dev` |
| Series | `SERIES_CANDIDATE` | `motionlib catalog search … --series` |
| Production | `PRODUCTION_READY` | default search |

Re-audit: `python3 scripts/wp11_quality_audit.py library --write`. Proof: `python3 scripts/wp11_three_tiers_proof.py library`.
