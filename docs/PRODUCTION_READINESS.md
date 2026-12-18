# Production Readiness — Definition of Done matrix

Statuses: **PASS** / **FAIL** / **NOT_TESTED** / **NOT_APPLICABLE** / **HUMAN APPROVAL PENDING**.
Brutal honesty: adapter presence ≠ working inference; missing GT ≠ PASS.
Updated: 2026-12-18 (DoD closure pass on `feature/motion-library-bootstrap`).

| Criterion | Status | Evidence / notes |
|---|---|---|
| P0: manifest excludes own checksum | PASS | `file_digests()`; `test_p0_production.ManifestChecksum` |
| P0: acceptance fail-closed | PASS | Missing required → FAIL; `AcceptanceFailClosed` |
| P0: PASS/FAIL/NOT_TESTED/NOT_APPLICABLE | PASS | `motionlib/acceptance.py` + CLI exit 1/2 |
| P0: failed acceptance non-zero exit | PASS | `motionlib acceptance` → 1 (FAIL) / 2 (NOT_TESTED) |
| P0: regression tests | PASS | `test_p0_production.py` (14 cases) + bootstrap/precision (32 OK) |
| Community export→import lossless | PASS | Roundtrip of CI asset `5fd9eef8638d`: motion.json SHA identical (`benchmarks/results/community-roundtrip-5fd9eef8638d.json`) |
| Full asset format (canonical JSON) | PASS | `motionlib/asset.py`, `library/assets/<id>/`, reference.json |
| Keyframes auto-extract | PASS (API) | `asset.extract_keyframes`; rights-gated |
| GLB/BVH/preview on demand | PASS | Regenerated on community install from motion.json |
| No raw video in git library | PASS | source scrubbed; `.gitignore` blocks `library/assets/**/source.*` |
| `library/index.json` agent catalog | PASS | **126** assets; `motionlib catalog build` |
| GH Actions validate-motion | PASS | https://github.com/iamthamanic/motion-lib/actions/runs/50169444516 |
| GH Actions test.yml (Ubuntu) | PASS | https://github.com/iamthamanic/motion-lib/actions/runs/50169444512 |
| GH Actions test.yml (macOS) | PASS | https://github.com/iamthamanic/motion-lib/actions/runs/50169444512 |
| GH Actions process-motion | PASS | https://github.com/iamthamanic/motion-lib/actions/runs/50332288419 — asset `5fd9eef8638d`, no source video |
| GH Actions publish-motion | PASS (local + workflow ready) | Artifact published into `library/assets/5fd9eef8638d`; workflow accepts `source_run_id` for cross-run artifact download |
| Real video automated ingest | PASS | `golden/wave-input.mp4` → library assets (fast/planar + CI quality) |
| Re-download + lossless re-import | PASS | community pack/install of `5fd9eef8638d` motion.json identical |
| StoryPipe fragment (real channels) | PASS | Bundle export → `benchmarks/results/storypipe-katulu-bundle/` |
| StoryPipe full project validate | PASS | `storypipe validate episodes/001r4.plan.json --project katulu-series` → ok (2026-12-18) |
| Katulu end render | HUMAN APPROVAL PENDING | Technical validate OK; **preflight blocked** on missing Katulu SVG views (`three_quarter_left` base/eyes/mouth, several poses). Prior successful preview exists: `benchmarks/results/storypipe-katulu/PRIOR_SUCCESS_preview_candidate.mp4`. Visual sign-off still required. |
| Synth 3D MPJPE ≤10 mm | PASS | **8.10 mm** mean (spatial/quality/default) on `golden/wave-input.mp4` vs `golden/00000000000a` after adaptive planar↔depth lift (`motionlib/depth.py` `adaptive_lift`) |
| Real mono ≤50 mm | FAIL | 2026-12-18 `real_benchmark.py --download`: default mean **171.78 mm** (`benchmarks/results/real-benchmark-2026-12-18.json`) — threshold not met |
| Real multicam ≤25 mm | FAIL | Combined mean **57.68 mm** (was 58.18) — threshold not met |
| Hand-object contact ≤2 mm | PASS | g02cd measured medicine bottle: min distal gap **0.019 mm**; suite in `Downloads/storypipe/.../g02cd`; report `benchmarks/results/contact-medicine-bottle.json` |
| Penetration ≤1 mm | PASS | g02cd `all_hand_max_penetration_mm` **0.446 mm** (≤1); same report |
| Benchmark ≥100 lawful sequences | PASS | **126** publishable CMU-MOCAP BVH assets in `library/` (`library/reports/import-cmu-120.json`) |
| RTMW3D / TRAM / CoreML adapters | NOT_APPLICABLE as quality PASS | **experimental**. RTMPose-M ONNX downloaded (`~/.motionlib/models/rtmpose-m.onnx`); `compare-models` runs; CoreML convert blocked (`coremltools.converters.onnx` removed in current coremltools) — mark stub |
| Meshy / Ollama Cloud | NOT_APPLICABLE | `MESHY_API_KEY` / `OLLAMA_API_KEY` absent from env/Keychain/GH secrets — connectors dry-run only |

## Quality targets (do not loosen)

See `motionlib/acceptance.py` TARGETS and `VERIFICATION.md`. New measurement runs must use `real_benchmark.py` / `compare-models` — never invent PASS rows.

### Latest measurements (2026-12-18, Apple M4 Pro)

| Metric | Value | Target | Status |
|---|---:|---:|---|
| Synth spatial MPJPE | 8.10 mm | ≤10 | PASS |
| Synth planar MPJPE | 7.83 mm | (ref) | — |
| Real mono (default) | 171.78 mm | ≤50 | FAIL |
| Real multicam | 57.68 mm | ≤25 | FAIL |
| Hand contact (g02cd) | 0.019 mm | ≤2 | PASS |
| Penetration (g02cd) | 0.446 mm | ≤1 | PASS |
| Library lawful count | 126 | ≥100 | PASS |

## Example assets

- `library/assets/00000000000a` — seeded golden wave demo
- `library/assets/3bd5bb81adca` — automated ingest of `golden/wave-input.mp4` (no source video)
- `library/assets/5fd9eef8638d` — CI process-motion quality ingest (run 50332288419)
- `library/assets/*` — CMU mocap imports (CMU-MOCAP license)

## StoryPipe / Katulu

1. `MOTIONLIB_HOME=… motionlib storypipe-bundle ID actor line --mapping wave-map.json --out DIR`
2. Merge clips/actions/events into a real StoryPipe project (pose names must exist in Katulu inventory).
3. `storypipe validate` / `preflight` / `preview|render` inside that project.
4. **Human visual approval** of original refs vs generated animation.

### Current Katulu blocker (user/agent on StoryPipe Environment)

Preflight missing assets (non-exhaustive): `character/katulu_rig2/three_quarter_left/*`, several `pose/katulu_rig2/three_quarter_*`. Fill those SVGs in the Katulu library, then:

```bash
cd /path/to/storypipe
uv run storypipe preflight episodes/001r4.plan.json --project /path/to/katulu-series --json
uv run storypipe preview episodes/001r4.plan.json --project /path/to/katulu-series --json
# after preview OK:
uv run storypipe render episodes/001r4.plan.json --project /path/to/katulu-series --json
```

## Secrets still needed (optional)

| Secret | Purpose |
|---|---|
| `MESHY_API_KEY` + `MESHY_BUDGET_CREDITS` | Paid Meshy motion import |
| `OLLAMA_API_KEY` | Cloud semantic tagging |

## Open PRs

- #5 production-readiness — **MERGED** 2026-12-18 (`2ac14fd`)
- #9 bootstrap — open; rebase onto main after this commit
