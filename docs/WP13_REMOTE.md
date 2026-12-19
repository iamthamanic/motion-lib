# WP13 — Remote catalog fetch (strict)

Proves **real** retrieval from GitHub (`raw.githubusercontent.com` / API-shaped paths), not a local checkout mirror alone.

## Publish branch

| Item | Value |
|------|--------|
| Remote ref | `goal/wp13-remote-fetch` (public fetchable branch) |
| Proof motion | `c013abad0001` — version **1.0**, tags `wp13`, `remote-proof` |
| Index | `library/index.json` v2 includes proof asset |
| Main | **2** demo assets only; branch-protection may block direct publish to `main` — use dedicated branch + PR |

## Agent commands

```bash
# Catalog (index only — no clone)
curl -fsSL "https://raw.githubusercontent.com/iamthamanic/motion-lib/goal/wp13-remote-fetch/library/index.json"

# Single motion (checksum-verified, no source video)
motionlib catalog fetch c013abad0001 \
  --dest /tmp/motion-cache \
  --ref goal/wp13-remote-fetch \
  --repo iamthamanic/motion-lib

# Automated proof (HTTP only)
python scripts/wp13_remote_proof.py --ref goal/wp13-remote-fetch --also-main-baseline
```

## WP11 SERIES_CANDIDATE (RC integration)

`goal/wp11-three-tiers` **SERIES_CANDIDATE** tier logic is cherry-picked onto this branch (`quality_status.py`, `catalog search --series`, `usage_tier_counts`). **Full merge into `goal/release-candidate-99` still required** via PR — do not assume RC tip until merged.

## Evidence

- `benchmarks/results/wp13-remote/remote_fetch_proof.json`
- PR / CI run URLs recorded in `STATE.md`

## Limitations

- Raw CDN lag after push
- `PRODUCTION_READY` remains human-gated; `--series` for automated render path
- Mono MPJPE gate unrelated to library publish