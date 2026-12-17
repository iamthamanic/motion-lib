# Production Readiness — Definition of Done matrix

Statuses: **PASS** / **FAIL** / **NOT_TESTED** / **NOT_APPLICABLE**.
Brutal honesty: adapter presence ≠ working inference; missing GT ≠ PASS.

| Criterion | Status | Evidence / notes |
|---|---|---|
| P0: manifest excludes own checksum | PASS | `file_digests()`; `test_p0_production.ManifestChecksum` |
| P0: acceptance fail-closed | PASS | Missing required → FAIL; `AcceptanceFailClosed` |
| P0: PASS/FAIL/NOT_TESTED/NOT_APPLICABLE | PASS | `motionlib/acceptance.py` + CLI exit 1/2 |
| P0: failed acceptance non-zero exit | PASS | `motionlib acceptance` → 1 (FAIL) / 2 (NOT_TESTED) |
| P0: regression tests | PASS | `test_p0_production.py` (14 cases) |
| Community export→import lossless | PASS | Roundtrip preserves `motion.json` + hands/face/reference |
| Full asset format (canonical JSON) | PASS | `motionlib/asset.py`, `library/assets/<id>/`, reference.json |
| Keyframes auto-extract | PASS (API) | `asset.extract_keyframes`; rights-gated; not required in every package |
| GLB/BVH/preview on demand | PASS | Regenerated on community install from motion.json |
| No raw video in git library | PASS | source scrubbed; `.gitignore` blocks `library/assets/**/source.*` |
| `library/index.json` agent catalog | PASS | `motionlib catalog build\|search\|show`; `docs/CI.md` |
| GH Actions validate-motion | PASS | https://github.com/iamthamanic/motion-lib/actions/runs/50168206871 |
| GH Actions test.yml (Ubuntu) | PASS* | Tests OK then job canceled when macOS matrix mate failed (*see below) |
| GH Actions test.yml (macOS) | FAIL → fix | `pip check` rejects mediapipe platform tag on macos-15; install itself works — softened in follow-up commit |
| GH Actions process/publish | NOT_TESTED | `workflow_dispatch` only; needs signed URL / artifact input |
| Real video automated ingest | PASS | `golden/wave-input.mp4` → `library/assets/3bd5bb81adca` (fast/planar) |
| Re-download + lossless re-import | PASS | community pack/install of `3bd5bb81adca` motion.json identical |
| StoryPipe fragment (real channels) | PASS | Channels/kinds from episode_plan.v3; bundle export OK |
| StoryPipe full project validate | NOT_TESTED | Needs `--project` with `storypipe.project.json` |
| Katulu end render | NOT_TESTED | No Katulu project wired; user visual approval required |
| Synth 3D MPJPE ≤10 mm | FAIL | Prior VERIFICATION: 17.38 mm (0.2.0 spatial) — target not met |
| Real mono ≤50 mm | FAIL | Prior: 127.88 mm mean — target not met |
| Real multicam ≤25 mm | FAIL | Prior: 58.18 mm — target not met |
| Hand-object contact ≤2 mm | NOT_TESTED | Metric plumbing exists; no lawful measured suite PASS |
| Penetration ≤1 mm | NOT_TESTED | Same — unproven on real grasp set |
| Benchmark ≥100 lawful sequences | NOT_TESTED | Scaffold + categories; lawful media not fully available |
| RTMW3D / TRAM / CoreML adapters | NOT_APPLICABLE as quality PASS | Marked **experimental**; available≠PASS |

## Quality targets (do not loosen)

See `motionlib/acceptance.py` TARGETS and `VERIFICATION.md`. New measurement runs must use `real_benchmark.py` / `compare-models` — never invent PASS rows.

## Example assets

- `library/assets/00000000000a` — seeded golden wave demo
- `library/assets/3bd5bb81adca` — automated ingest of `golden/wave-input.mp4` (no source video)

## StoryPipe / Katulu

1. `motionlib storypipe-bundle ID actor line --mapping wave-map.json --out DIR`
2. Merge clips/actions/events into a real StoryPipe project (pose names must exist in Katulu inventory).
3. `storypipe preflight` / `render` inside that project.
4. **Human visual approval** of original refs vs generated animation.
