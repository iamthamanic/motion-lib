# Changelog

## Release candidate 99 — library integration (2026-12-19)

- **WP09–WP14** integrated on `goal/release-candidate-99` → [PR #18](https://github.com/iamthamanic/motion-lib/pull/18).
- **WP10** complete catalog **3716** unique motions ([PR #20](https://github.com/iamthamanic/motion-lib/pull/20)): CMU **2233**, 100STYLE **1187**, ACCAD **245**, Quaternius **48**, unknown **3**.
- **WP10-PERF:** SQLite dedupe, lean interchange; ~**21 motions/min** ingest (1000/min stretch target **not** met).
- CI @ RC tip `ac06582d`: MotionLib, **validate-motion**, wp13, wp14 **PASS**.
- **WP08** video recognition remains **PARTIAL** (real mono **53.80 mm** FAIL; threshold **50 mm** unchanged).
- **Katulu** technical render PASS; visual sign-off **PENDING_VISUAL_APPROVAL**.
- `PRODUCTION_READY` count **0** by design. Mixamo / Meshy / UAL2 / KinemIQ **SKIPPED** (policy).
- Audit: [`docs/FINAL_RELEASE_AUDIT.md`](FINAL_RELEASE_AUDIT.md).

## Unreleased — DoD closure (2026-12-18)

- **WP06** GitHub source-import pipeline: `import-finalize`, staging/quarantine, resume ingest-state, publish-motion alignment.
- **WP05** native StoryPipe adapter (`motionlib/storypipe_adapter.py`) with render proof.
- **WP07** StoryPipe starter catalog + regression harness.
- Ankle Z amplify pass-2 (per-cam -0.05/-0.05/0.10/-0.05): real mono **53.62 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-az2.json`.
- Soft-IK iters=16 on softtip stack: real mono **53.70 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-sik16.json`.
- Soft-IK tip_w cam0/1 (8/6) on magank: real mono **53.70 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-softtip.json`.
- MAG-27 ankle limb_dir (per-cam 0.3/0.2/0.1/0): real mono **53.73 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-magank.json`.
- **WP08** video recognition PARTIAL: secured defaults (knee/shoulder Zamp off); re-verify mono **53.80 mm** FAIL; multicam **21.27 mm** PASS; synth **6.60 mm** PASS. Gate: `motionlib/video_recognition.py`; doc: `docs/WP08_VIDEO_RECOGNITION.md`. Evidence: `real-benchmark-2026-12-19-wp08-verify.json`, `wp08-independent-videos.json`.
- Elbow Z amplify (per-cam -0.1/-0.1/0.15/0.1 post tipz): real mono **54.14 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-elz.json`.
- Ankle+wrist Z amplify: real mono **54.27 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-tipz.json`.
- Wrist Z amplify (per-cam 0/0/0.15/0.15 post soft-IK): real mono **54.27 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-tipz.json`. Elbow-drag residual rejected (full 70.28; proxy false positive).
- Post-length wrist MLP (s=0.05): real mono **54.57 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-wristmlp.json`.
- Limb length snap 4-seg (af0.5/as0.8/au0.2/at0.3): real mono **54.60 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-limblen4.json`.
- Tip length snap (forearm/shank α0.5): real mono **54.82 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-tiplen.json`.
- Aniso residual 0.08/0.12 + bone/sh per-cam: real mono **55.24 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-anisobone.json`.
- Per-cam wrist_mp + postpca CS: real mono **55.38 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-wristcam.json`.
- PCA α=0.75 + soft-IK n=12: real mono **55.73 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-pca75.json`.
- Soft-IK hip/knee weights: real mono **55.95 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-softikhk.json`.
- Soft-IK per-cam shoulder weights: real mono **56.10 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-softiksh.json`.
- Per-cam ensemble + soft-IK: real mono **56.30 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-enscam.json`.
- Per-cam soft-IK packing: real mono **56.63 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-softikcam.json`.
- Soft-IK packing (tip_w=4/mid_w=3/a=0.25/n=8) + extremity cam_shrink retune: real mono **57.04 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-softik.json`.
- Postpca CS (0.25/0.20/0.40/0.55) + bone0.65/el0.30/wr0.30/post_w0.55: real mono **57.45 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-cscombo.json`.
- Ensemble MP0.18/FT0.18/Mix0.12: real mono **57.65 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-ens3.json`.
- Ensemble MP0.15/FT0.22/Mix0.15: real mono **57.69 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-ens2.json`.
- Post-wrist 0.6 + elbow-dir 0.25: real mono **57.91 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-retune3.json`.
- Ens σ1.25 + bone α0.55 + wrist σ1.0: real mono **57.95 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-retune2.json`.
- Postfk cam shrink [0.05,0,0.03,0.02] + per-cam shoulder: real mono **58.24 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-postfk03.json`.
- Per-cam shoulder α [0.10,0.15,0.20,0.15]: real mono **58.39 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-shcam.json`.
- Extremity MLP (64×64) + FT shoulder-dir: real mono **58.45 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-extmlp.json`.
- FT shoulder-dir α=0.2 + per-cam extremity: real mono **58.90 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-shoulder.json`.
- Per-cam extremity shrink [0.12,0.07,0.02,0.09]: real mono **59.17 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-extcam.json`.
- FT-elbow/knee dir + MixSTE wr/an + cam extremity Ridge (s=0.08): real mono **59.36 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-extremity.json`.
- MixSTE elbow-dir α=0.25 + cam postlimb: real mono **60.16 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-elbowdir.json`.
- Cam-matched post-limb Ridge (s=0.12): real mono **60.46 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-postlimbcam.json`.
- Post-limb Ridge (s=0.08) + wrist smooth σ=1.25: real mono **60.95 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-postlimb2.json`.
- Retune limb-dir α=0.15 + FT 0.28 + wrist_mp 0.42: real mono **61.16 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-retune.json`.
- MixSTE limb-dir (fore/ankle α=0.2) + wrist_mp=0.4 + bone-scale: real mono **61.22 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-limbdir.json`.
- Trial_2 bone-chain scale (α=0.75) + tip-restore iter: real mono **61.41 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-bonescale.json`. VP-FT-Trial2 / Depth-Anything Z rejected (domain mismatch).
- FT-H36M ensemble (MP 0.10 / FT 0.25) + per-cam postpca shrink: real mono **62.61 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-ftcam.json`.
- Aniso residual sxy=0.10 / sz=0.15 + PCA α=0.7 + postpca: real mono **64.01 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-aniso.json`.
- Pose2Sim residual shrink 0.15 + PCA α=0.7 + postpca: real mono **64.16 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-shrink15.json`.
- PCA α=0.7 + post_w=0.5 / post_a=0.1 with postpca Ridge: real mono **65.14 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-pca07.json`.
- Trial_2 post-PCA rich Ridge residual (α=0.3, s=0.25, σ=1): real mono **65.56 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-postpca.json`. Soft-IK ray/sphere rejected (fights LOO GT).
- Post-PCA wrist 0.35 + ankle 0.20 limb blend: real mono **67.57 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-postlimb.json`.
- Post-PCA elbow-relative wrist blend 0.25: real mono **67.98 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-postwrist.json`.
- Wrist MP blend 0.5 / ankle 0.1 + PCA/offsets: real mono **68.56 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-wrist.json`.
- Trial_2 PCA prior + offset recalibrate: real mono **69.00 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-pcaoff.json`.
- Trial_2 cam-matched PCA pose prior (k=3, α=0.8, T2-tuned): real mono **71.81 mm** FAIL; multicam **21.27 mm** PASS. Evidence: `real-benchmark-2026-12-19-pca.json`.
- Trial_2 post-FK residual (s=0.05): real mono **80.87 mm** FAIL; multicam PASS. Evidence: `real-benchmark-2026-12-19-postfk.json`.
- Trial_2 aug-distill cam MLP: real mono **81.86 mm** FAIL; multicam PASS. Evidence: `real-benchmark-2026-12-19-t2aug.json`.
- Honest Trial_2-only cam MLP residual: real mono **81.96 mm** FAIL; multicam PASS. Evidence: `real-benchmark-2026-12-19-t2only.json`.
- **Integrity:** Demo_Batch `trial1_*` SHA256-identical to SinglePerson eval videos — purged from residual training; invalidated T1+T2 results (81.53 / 79.41). Retrain Trial_2-only.
- Cam-matched Trial_1+2 MLP residual + ankle 0.2: real mono **79.41 mm** FAIL; multicam PASS. Evidence: `real-benchmark-2026-12-19-cammlp.json`.
- Trial_1+2 MLP(256,128,64) residual: real mono **81.53 mm** FAIL; multicam PASS. Evidence: `real-benchmark-2026-12-19-t12mlp.json`.
- Anisotropic-only Trial_2 residual (sxy=0.25,sz=0.30) rejected: **86.37 mm**.
- MLP(256,128) Trial_2 residual shrink=0.18: real mono **83.93 mm** FAIL; multicam PASS. Thresholds unchanged. Evidence: `real-benchmark-2026-12-19-mlp256.json`.
- MLP Trial_2 residual + VideoPose3D: real mono **84.99 mm** FAIL; multicam PASS (superseded).
- Rich Trial_2 residual (ens+mix+vp): real mono **86.44 mm** FAIL
- Pose2Sim Trial_2 Ridge α=10 shrink=0.175 + VideoPose3D: real mono **88.04 mm** FAIL (superseded)
- Pose2Sim Trial_2 residual (shrink 0.2) + VideoPose3D ensemble: real mono **89.78 mm** FAIL (superseded)
- VideoPose3D COCO (+ MixSTE/MB-81, ankle blend): real mono **92.42 mm** FAIL (superseded); multicam **21.27 mm** PASS; synth **6.60 mm** PASS. Soft-2D ensemble rejected (102.65). Evidence: `real-benchmark-2026-12-19-vp.json`. VideoPose3D weights are CC-BY-NC (optional local).
- Post-ensemble temporal smooth σ=2: real mono **95.39 mm** FAIL (−0.13 mm vs 95.52); multicam **21.27 mm** PASS. Rejected: MAG+TT (127 mm), Depth-Anything, STCFormer, geometric/QCA lift, mirror avg. Evidence: `real-benchmark-2026-12-19-smooth2.json`.
- Ensemble MP weight default **0.35** (was 0.45): real mono **95.52 mm** FAIL (−0.34 mm vs 95.86); multicam **21.27 mm** PASS held. Thresholds unchanged. Sweep: `benchmarks/runners/sweep_mono_ensemble_weights.py`.
- MixSTE-243 + MotionBERT-81 + MediaPipe multi-ensemble (prior): synth **6.60 mm** PASS; real mono **95.86 mm** FAIL (free-tooling floor; PA ≈76 mm); multicam **21.27 mm** PASS. Thresholds unchanged.
- Git persistence: root `STATE.md` + `docs/GIT_PERSISTENCE.md` (15-min commit/push cadence for agents).
- Raw-MP preference + MotionBERT-27 ONNX ensemble (earlier): mono **98.04 mm**; multicam **21.27 mm**.
- Spatial Heavy + adaptive lift (`planar_gamma=2`) + optional RTMPose XY: synth MPJPE **5.48 mm**; real mono **128.14 mm**; multicam **31.08 mm** (historical morning numbers).
- Multiview `reconstruct()` re-detects body XY with RTMPose-M to align with Pose2Sim-style GT.
- Katulu technical endrender PASS (`benchmarks/results/storypipe-katulu/render_candidate.mp4`); visual sign-off PENDING_VISUAL_APPROVAL.
- Mixamo/Meshy/Ollama Cloud/CoreML documented SKIPPED (policy / no keys / converter missing).
- Unit suite re-run: 57 OK (3 skipped). CMU library still **126** lawful assets; process-motion CI E2E unchanged.

## Unreleased — library bootstrap

- Multi-source import: CMU, 100STYLE, Quaternius, ACCAD, KinemIQ, Meshy API, Mixamo (local FBX).
- Universal importers: BVH (native), FBX/GLB/BLEND (multi-clip Blender), ASF/AMC, C3D, video fallback.
- License quarantine, dedup families, Ollama Cloud semantic (`OLLAMA_API_KEY`, glm-5.3-flash).
- Workflows: `import-source.yml`, `update-library-index.yml`. CLI: `import-source`, `extract-clips`, `dedup-scan`, `license-gate`.
- Docs: [LIBRARY_BOOTSTRAP.md](LIBRARY_BOOTSTRAP.md). Issues #6 #7 #8.


## 1.0.1

- P0: manifest checksum never self-hashes; acceptance fail-closed with PASS/FAIL/NOT_TESTED/NOT_APPLICABLE; CLI non-zero exit.
- Community export/import preserves hands/face/reference/canonical JSON (lossless motion.json roundtrip).
- GitHub library layout `library/assets/` + `library/index.json`; `motionlib catalog`.
- Workflows: `process-motion.yml`, `validate-motion.yml`, `publish-motion.yml` (no raw video in git).
- StoryPipe channel/kind enums aligned to episode_plan.v3; production readiness matrix in `docs/PRODUCTION_READINESS.md`.
- Adapters RTMW3D/TRAM/CoreML marked experimental (available ≠ quality PASS).

## 1.0.0

- Production acceptance gate (`motionlib acceptance ID`) with documented targets.
- Benchmark library scaffolding for ~100 sequences (`benchmarks/`).
- Modes Fast / Quality / Production wired end-to-end through ingest + CLI.
- StoryPipe Katulu-ready bundle + render hook manifests.
- Cloud tagging first-class: `motionlib tag` uses OpenRouter when `OPENROUTER_API_KEY` is set (no local Ollama required). Env: `MOTIONLIB_CLOUD_MODEL`, `MOTIONLIB_OPENROUTER_BASE_URL`, `MOTIONLIB_TAG_BACKEND`, `--local` / `--send-six-frames-to-openrouter`. `motionlib doctor` reports tagging status.

## 0.9.0

- Community Library workflow docs and index helpers.
- Install / Apple Silicon (M4 Pro) probe scripts.
- Hardware test script `scripts/hw_m4_probe.py`.

## 0.8.0

- Anime/cartoon heuristic detection harness (`motionlib anime-check`).
- AI tagging live hooks remain explicit (`motionlib tag`); semantic search unchanged.
- Optional auto-tag routing notes in INSTALL.md.

## 0.7.0

- Universal retargeting with axis alignment maps in rig profiles.
- StoryPipe end-render hooks (`storypipe-hook.json`, `motionlib storypipe-bundle`).

## 0.6.0

- IK / collision correction (`--ik`, Production mode) via scipy fallback; Mink optional.
- Physical stabilization integrated with temporal clamp.

## 0.5.0

- Finger chains mapped to export (`hands.json`).
- Object geometry + real 3D contact checks (`contact_3d`), not only 2D overlap.

## 0.4.0

- ByteTrack multi-person IDs (`motionlib people`, Production).
- Occlusion-tolerant association; camera motion path helper (`camera_recon`).

## 0.3.0

- RTMW3D / RTMPose ONNX adapter (optional weights).
- Model comparison harness: MediaPipe vs RTMW3D vs spatial (`motionlib compare-models`).
- Monocular depth: root Z no longer zeroed; forward/back motion preserved.

## 0.2.0

- MediaPipe Heavy + perspective limb fusion, multiview, people, StoryPipe clip mapping.
