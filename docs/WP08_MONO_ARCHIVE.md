# WP08 mono optimization — archived (do not merge to RC)

**Status:** parked on branch `archive/wp08-mono-partial` — **not** part of Final Production Release / RC merge.

## Official WP08 gate measurement (unchanged thresholds)

| Metric | Value | Target | Gate |
|---:|---:|---:|---|
| Real mono MPJPE | **53.80 mm** | ≤50 mm | **FAIL** |
| Real multicam MPJPE | 21.27 mm | ≤25 mm | PASS |
| Synth spatial MPJPE | 6.60 mm | ≤10 mm | PASS |

Evidence: `benchmarks/results/real-benchmark-2026-12-19-wp08-verify.json`

Post-gate experiments reached **~53.62 mm** at best (still FAIL). Thresholds unchanged.

## Policy (2026-12-19)

No automated mono benches on integration/RC branches. No cron/launchd hooks in repo.
