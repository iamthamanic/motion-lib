# WP14 — Fresh-checkout end-to-end integration

Proves **production** and **development** agent paths from a clean tree after `pip install .`, without manual intermediate steps.

## Base refs

| Ref | Role |
|-----|------|
| `origin/goal/wp13-github` | WP13 GitHub retrieve + StoryPipe adapter |
| `origin/goal/wp09-integration` | Integration target (WP09–WP12 scope) |
| Branch `goal/wp14-e2e` | WP14 harness + packaging fixes |

## Fresh checkout (exact commands)

```bash
git clone https://github.com/iamthamanic/motion-lib.git motion-lib && cd motion-lib
git fetch origin goal/wp14-e2e && git checkout goal/wp14-e2e
# Requires Python 3.11 or 3.12 (see pyproject.toml)
python3.12 -m venv .venv && source .venv/bin/activate
python -m pip install -U pip && python -m pip install .
python -m pip check   # mediapipe wheel may warn on some platforms; tests still run on linux CI
python scripts/wp14_fresh_e2e.py
python scripts/wp14_fresh_e2e.py --try-remote   # optional: live github.com index + fetch
```

Alternative: git worktree (same commit, isolated directory):

```bash
git fetch origin goal/wp14-e2e
git worktree add ../motion-lib-wp14-e2e goal/wp14-e2e
cd ../motion-lib-wp14-e2e && …  # same venv + script steps
```

## What the harness checks

| Phase | Step | Agent path |
|-------|------|------------|
| bootstrap | `pip install`, unittest WP11+WP12+WP13+catalog | both |
| **production** | `catalog search` (PRODUCTION_READY gate) | series production catalog |
| **production** | `agent_shot_pipeline` × 8 WP12 roles | StoryPipe search→select→retarget→clip |
| **production** | `retrieve_published_motion` (local mirror) | published package fetch |
| **production** | `scripts/wp13_github_proof.py` | import→publish→retrieve chain |
| **production** | `--try-remote` GitHub raw fetch | agents without full clone |
| **development** | `motionlib catalog search --dev` (WP11) | TECHNICALLY_VALIDATED search |
| **development** | `catalog stats` | index health |
| **development** | starter catalog regression harness | reproducible regression refs |
| **development** | `wp12_storypipe_proof.py --regression` | WP12 evidence bundle |

Evidence: `benchmarks/results/wp14-e2e/pass_fail_matrix.json` (+ `wp12-artifacts/`).

## Production vs development

- **Production catalog search** returns **empty** while `PRODUCTION_READY` count is 0 — correct gate behaviour (see WP11). StoryPipe shot planning uses **starter-catalog pins** + local `library/` assets (`TECHNICALLY_VALIDATED`).
- **Development** path uses `--dev` / `TECHNICALLY_VALIDATED` for engine and regression work.

## Remote GitHub vs local library

| Source | When |
|--------|------|
| **Local `library/`** in clone | Full catalog (hundreds of TECHNICALLY_VALIDATED assets), all WP12 starter roles |
| **`main` on github.com** | Sparse publish proof; remote index may list only a **small** published subset. `catalog fetch` + `retrieve_published_motion` work when the motion id exists at `ref`. |
| **Local mirror** (`local_mirror_root` / `--local-mirror`) | CI and offline E2E; reads `library/` from the checkout |

WP10 **100STYLE** full corpus is **not** required for WP14.

## Limitations

- Mono video MPJPE **53.80 mm** remains **FAIL** (WP08); not a WP14 gate.
- No raw `source.*` video in published packages.
- After `pip install`, rig profiles resolve from **checkout cwd** (`library/` + `rig_profiles/`); pose sets ship in `motionlib/data/`.

## Verification

```bash
python scripts/wp14_fresh_e2e.py
python -m unittest test_wp12_storypipe test_wp13_github -q
```