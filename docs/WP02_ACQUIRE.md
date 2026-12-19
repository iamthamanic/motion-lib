# WP02 — Autonomous free motion acquisition

Work package: multi-source lawful ingest into the MotionLib pipeline (`motionlib import-source`).

## Source status (2026-12-19)

| Source | Status | Notes |
|---|---|---|
| **CMU** | **DONE** | `una-dinosauria/cmu-mocap` GitHub mirror; **123** catalog assets (`category: cmu`). |
| **100STYLE** | **PARTIAL** | Zenodo [8127870](https://zenodo.org/records/8127870) `100STYLE.zip` auto-downloaded to `library/_inbox/100style/` (**1215** BVH on disk). Batch import `--max-files 15` may still be running; reports under `library/reports/import-100style-wp02.json`. |
| **Quaternius UAL1** | **DONE** | itch Standard zip gated; ingested via CC0 glTF mirror [J-Ponzo/gltf-universal-animation-library](https://github.com/J-Ponzo/gltf-universal-animation-library) → **46** publishable clips (`category: quaternius`). |
| **Quaternius UAL2** | **SKIPPED** | [itch UAL2](https://quaternius.itch.io/universal-animation-library-2): name-your-price requires interactive purchase / payment-method selection; `download_url` returns HTML without session. |
| **ACCAD** | **DONE** | BVH zips from [ACCAD Open Motion](https://accad.osu.edu/research/motion-lab/mocap-system-and-data) → **191** catalog assets (`category: accad`); **304** BVH files on disk under `library/_inbox/accad/`. |
| **KinemIQ** | **SKIPPED** | [itch pack](https://kinemiq.itch.io/free-game-animations): same itch download gate; drop `KinemIQ_Free_Animations_CC0_FBX.zip` under `library/_inbox/kinemiq/` for manual ingest. |
| **Mixamo** | **SKIPPED** | Repo policy — local FBX only (`private/mixamo/`). |
| **Meshy** | **SKIPPED** | Repo policy — no free API budget. |

## Catalog after WP02

- `library/index.json` — **363** assets (`accad` 191, `cmu` 123, `quaternius` 46, `humanoid` 2, `Demo` 1).
- Rebuild: `motionlib catalog build library`

## Evidence (local, gitignored)

- `library/reports/wp02-acquire-summary.json`
- `library/reports/import-{accad,quaternius,100style}-wp02.json`
- Raw archives: `library/_inbox/` (gitignored)

## Code

- `motionlib/sources/remote.py` — Zenodo, ACCAD scrape, Quaternius mirrors
- Connector `prepare_cache()` + `batch_ingest` hook
- `motionlib/convert.py` — glTF import + Quaternius/DEF bone mapping for Blender subprocess