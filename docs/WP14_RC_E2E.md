# WP14 — RC strict end-to-end (prod + dev agents)

Stricter definition of done on shared release candidate `goal/release-candidate-99`, with WP11 **SERIES_CANDIDATE** search, WP12 **FK StoryPipe render** (MP4 + frames), and WP13 **HTTP remote fetch**.

## RC integration (2026-12-19)

| Source branch | Tip (origin) | RC merge |
|---------------|--------------|----------|
| `goal/wp11-three-tiers` | `8faeb25` | SERIES_CANDIDATE tier + `--series` CLI |
| `goal/wp12-real-render` | `454abe1` | `storypipe_fk` / `storypipe_render` + proof artifacts |
| `goal/wp13-remote-fetch` | `2dab2d8` | Remote GitHub catalog fetch (PR #19) |

Index integrity: **450** rows / **450** unique IDs after WP11 audit on RC (not faked; WP10 **100STYLE** full corpus may still be incomplete off-RC).

## Fresh checkout

```bash
git fetch origin goal/wp14-rc-e2e goal/release-candidate-99
git worktree add ../motion-lib-wp14-rc-e2e origin/goal/wp14-rc-e2e
cd ../motion-lib-wp14-rc-e2e
python3.12 -m venv .venv && source .venv/bin/activate
python -m pip install .
python scripts/wp14_rc_e2e.py --remote-ref goal/wp14-rc-e2e
```

Requires local StoryPipe (`integration/motionlib-wp12`) and Katulu rig library for FK MP4 render.

## Harness (`scripts/wp14_rc_e2e.py`)

| Phase | Step | Gate |
|-------|------|------|
| bootstrap | pip + unittest WP11–13 + catalog integrity | both |
| bootstrap | index counts / unique IDs | both |
| **production** | `catalog search … --series` non-empty | FAIL if empty / stub |
| **production** | select SERIES_CANDIDATE asset (not pin-only) | catalog motion |
| **production** | `retrieve_published_motion` HTTP (mirror fallback logged) | real package files |
| **production** | retarget + episode plan (clip keys + kinematics frames) | not JSON-only |
| **production** | StoryPipe FK render MP4 + PNG frames | `fk_joint_angles` path |
| **development** | `catalog search --dev` | TECHNICALLY_VALIDATED |
| **development** | starter regression + FK sidecar | IK/FK/retarget |

Evidence: `benchmarks/results/wp14-rc-e2e/pass_fail_matrix.json` (render paths inside JSON).

## Limitations

- `PRODUCTION_READY` count **0** until visual approval workflow.
- Mono video MPJPE **53.80 mm** remains **FAIL** (WP08); not a WP14 gate.
- Remote fetch needs index + assets published on github.com at `--remote-ref`.
- Goal remains **active** — do not call `UpdateGoal` complete.