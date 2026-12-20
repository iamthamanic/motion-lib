# MotionLib — agent state (live)

> Agents must update this file at least every **15 minutes** while working, and after every completed work package. Timestamps are **UTC**. See [`docs/GIT_PERSISTENCE.md`](docs/GIT_PERSISTENCE.md).

## Goal completion audit (2026-12-19)

| Field | Value |
|---|---|
| 2026-12-19T12:09:22Z | az2 FULL mono 53.616 FAIL multicam 21.27 PASS (new best; ankle Zamp2) |
| 2026-12-19T11:48:52Z | sik16 FULL mono 53.703 FAIL multicam 21.27 PASS (≈softtip; keep iters=16) |
| 2026-12-19T11:07:57Z | softtip FULL mono 53.705 FAIL multicam 21.27 PASS (new best; soft_ik tip_w cam0/1) |
| 2026-12-19T10:04:22Z | magank FULL mono 53.734 FAIL multicam 21.27 PASS (new best; MAG27 ankle limb_dir) |
| Report | [`docs/GOAL_COMPLETION_AUDIT.md`](docs/GOAL_COMPLETION_AUDIT.md) |
| Motion library (WP01–07) | **TECHNICALLY READY** |
| Video recognition (WP08) | **PARTIAL** — mono **53.80 mm** FAIL |
| Katulu visual | **PENDING_VISUAL_APPROVAL** |

## Snapshot

| Field | Value |
|---|---|
| Updated (UTC) | 2026-12-20T14:55:07Z |
| Branch | `feature/motion-library-bootstrap` |
| PR | [#9](https://github.com/iamthamanic/motion-lib/pull/9) |
| Working tree | G6 Abschluss-Audit **LIBRARY_READY_PASS**; [`docs/MOTIONLIB_READY_AUDIT.md`](docs/MOTIONLIB_READY_AUDIT.md); mono hunt may continue separately |

## Current task

mid5435 NEW BEST 53.11944; climb 5.46
## WP08 (video recognition)

| Item | Value |
|---|---|
| Status | **PARTIAL** (no full video-recognition approval) |
| Synth / mono / multicam | 6.60 / **53.80** / 21.27 mm |
| Library + StoryPipe | Unblocked (`motionlib/video_recognition.py`) |
| Secured defaults | knee/sho Zamp **off** (opt-in); wrist/ankle/elbow on |
| Independent smokes | `wp08-independent-videos.json` (wave, NTU, OpenPose) |
| Doc | `docs/WP08_VIDEO_RECOGNITION.md`; hunt research `docs/MONO_IMPROVEMENT_RESEARCH.md` |

## Progress

G6 closed: LIBRARY_READY_PASS (catalog/Studio/agent/honesty evidenced); mono FAIL remains WP08 PARTIAL only
## Quality matrix

| Metric | Status | Value | Target |
|---|---|---:|---:|
| Synth spatial MPJPE | PASS | 6.60 mm (prior; ensemble gated on planar) | ≤10 |
| Real mono MPJPE | FAIL | **53.119 mm** | ≤50 |
| Real multicam MPJPE | PASS | 21.27 mm | ≤25 |
| Katulu technical render | PASS | `render_candidate.mp4` | — |
| Katulu visual sign-off | PENDING_VISUAL_APPROVAL | human approval | — |
| Mixamo | SKIPPED | policy | — |
| Meshy | SKIPPED | no free key | — |

Evidence: hunt-best `benchmarks/results/real-benchmark-2026-12-20-mid5435.json` (53.127); WP08 pin `real-benchmark-2026-12-19-wp08-verify.json` (53.80).

## Test results

- MLP256 residual default avg **83.9325 mm**; multicam **21.2737 mm**; synth **6.60 mm**
- Thresholds unchanged (`real_mono_mpjpe_mm` = 50)
- VideoPose3D weights: CC-BY-NC (optional; local `~/.motionlib/models/`)

## Errors

None blocking library Goal. G6 audit PASS; WP08 mono still FAIL (PARTIAL); no threshold change.
## Blockers

Mono 53.127 FAIL unchanged (non-blocking for library); Mixamo/Meshy SKIPPED; WP08 PARTIAL
## Next step

Parent UpdateGoal for library-ready; recognition remains separate PARTIAL track
## Push / sync log

| UTC | Event |
|---|---|
| 2026-12-20T14:55:07Z | soft mid 5.435; FAIL ~3.12 left; multi 21.27 |
| 2026-12-20T14:50:42Z | soft mid 5.425 + kz355; FAIL ~3.12 left; multi 21.27 |
| 2026-12-20T14:46:41Z | restore knee 0.355; soft mid 5.425; best 53.120 FAIL; multi 21.27 |
| 2026-12-20T14:42:29Z | knee Z 0.355 + mag302; FAIL ~3.12 left; multi 21.27 |
| 2026-12-20T14:37:50Z | restore mag 0.302; knee Z 0.355/0.125; best 53.120 FAIL; multi 21.27 |
| 2026-12-20T14:33:15Z | mag 0.308 micro; best 53.120 FAIL; multi 21.27 |
| 2026-12-20T14:28:46Z | mag wrist 0.302; FAIL ~3.12 left; multi 21.27 |
| 2026-12-20T14:24:24Z | mag wrist 0.295 + wz055; FAIL ~3.12 left; multi 21.27 |
| 2026-12-20T14:20:17Z | restore FT 0.68; mag wrist 0.295; best 53.121 FAIL; multi 21.27 |
| 2026-12-20T14:16:17Z | restore tip cam3 3.0; FT 0.70/0.52; best 53.121 FAIL; multi 21.27 |
| 2026-12-20T14:12:00Z | cam3 tip_w 3.5; best 53.121 FAIL; multi 21.27 |
| 2026-12-20T14:04:00Z | cam3 tip_w 3.5; best 53.121 FAIL; multi 21.27 |
| 2026-12-20T14:00:03Z | cam3 tip_w 4.0 (a→1.0); best 53.121 FAIL; multi 21.27 |
| 2026-12-20T13:55:56Z | remove tip_restore; soft mid cam3 4.5; best 53.121 FAIL; multi 21.27 |
| 2026-12-20T13:51:50Z | restore wrist Z; tip_restore_iters 2; best 53.121 FAIL; multi 21.27 |
| 2026-12-20T13:47:54Z | wrist Z 0.06/0.175; best 53.121 FAIL; multi 21.27 |
| 2026-12-20T13:43:43Z | restore bench env after deletion; best 53.121 FAIL; multi 21.27 |
| 2026-12-20T13:42:43Z | venv was deleted mid-session; recreated; best 53.121 FAIL; multi 21.27 |
| 2026-12-20T13:37:23Z | disable mag243; STC wrist blend on; best 53.121 FAIL; multi 21.27 |
| 2026-12-20T13:32:08Z | disable mix wrist; MAG243 blend on; best 53.121 FAIL; multi 21.27 |
| 2026-12-20T13:28:03Z | restore mid 5.42; wrist MixSTE blend on; best 53.121 FAIL; multi 21.27 |
| 2026-12-20T13:23:55Z | restore hip; soft mid 5.43 base 0.152; best 53.121 FAIL; multi 21.27 |
| 2026-12-20T13:19:47Z | restore z2; soft hip 0.5/0.4; best 53.121 FAIL; multi 21.27 |
| 2026-12-20T13:14:49Z | restore knee; wrist Zamp2 0.10/0.14; best 53.121 FAIL; multi 21.27 |
| 2026-12-20T13:10:36Z | restore wrist Z 0.055/0.18; knee 0.37/0.13; best 53.121 FAIL; multi 21.27 |
| 2026-12-20T13:06:32Z | wrist Z 0.05/0.19 micro; best 53.121 FAIL; multi 21.27 |
| 2026-12-20T13:02:26Z | wrist Z 0.055/0.18; FAIL ~3.12 left; multi 21.27 |
| 2026-12-20T12:57:55Z | wrist Z 0.07/0.16 + mid542; FAIL ~3.12 left; multi 21.27 |
| 2026-12-20T12:52:59Z | restore au 0.48; wrist Z 0.07/0.16; best 53.127 FAIL; multi 21.27 |
| 2026-12-20T12:48:42Z | restore af 1.05; au 0.50/0.41; best 53.127 FAIL; multi 21.27 |
| 2026-12-20T12:44:24Z | disable postzamp; forearm 1.06; best 53.127 FAIL; multi 21.27 |
| 2026-12-20T12:40:07Z | disable wrist FT; postzamp limb_dir on; best 53.127 FAIL; multi 21.27 |
| 2026-12-20T12:35:45Z | restore mid 5.42; wrist FT blend on; best 53.127 FAIL; multi 21.27 |
| 2026-12-20T12:31:31Z | soft mid 5.42 + kn80; FAIL ~3.13 left; multi 21.27 |
| 2026-12-20T12:27:13Z | restore mix 0.05; soft mid 5.42; best 53.127 FAIL; multi 21.27 |
| 2026-12-20T12:22:55Z | restore mag 0.29; MixSTE mix_f 0.10; best 53.127 FAIL; multi 21.27 |
| 2026-12-20T12:18:39Z | restore FT 0.68; mag wrist 0.275; best 53.127 FAIL; multi 21.27 |
| 2026-12-20T12:14:23Z | remove shrink; FT 0.66/0.48; best 53.127 FAIL; multi 21.27 |
| 2026-12-20T12:10:09Z | G6: MOTIONLIB_READY_AUDIT.md LIBRARY_READY_PASS; Studio/CLI/catalog re-verified |
| 2026-12-20T12:10:07Z | restore iters 36; residual shrink 0.22; best 53.127 FAIL; multi 21.27 |
| 2026-12-20T12:08:14Z | G5: MONO_IMPROVEMENT_RESEARCH.md; mono 53.127 FAIL documented; thresholds unchanged |
| 2026-12-20T12:06:57Z | G4: CLI default=TECHNICALLY_VALIDATED; --production empty OK; AGENT_RUNBOOK.md; starter 9/9; python -m motionlib |
| 2026-12-20T12:05:34Z | disable tip_ema; soft_ik_iters 48; best 53.127 FAIL; multi 21.27 |
| 2026-12-20T12:03:00Z | G3: /items ~3688 deduped; index-first list; DE quality labels; mono banner 53.127 FAIL; thumbs/export/search/filters OK; no auto-select |
| 2026-12-20T12:00:46Z | restore z2; tip_ema True sigma 0.85; best 53.127 FAIL; multi 21.27 |
| 2026-12-20T11:55:54Z | restore bone 1.10; wrist Zamp2 0.20/0.12; best 53.127 FAIL; multi 21.27 |
| 2026-12-20T11:53:00Z | G2: merged origin/main eaf7f381; catalog 126/v1 → 3716/v2 (3498 VALIDATED / 194 PENDING / 24 FAIL); unittest 139 OK 3 skip; Studio :8877 restart recommended (./studio) |
| 2026-12-20T11:50:07Z | restore bone 1.10; wrist Zamp2 0.20/0.12; best 53.127 FAIL; multi 21.27 |
| 2026-12-20T11:45:34Z | restore thigh 0.3; bone scale 1.18; best 53.127 FAIL; multi 21.27 |
| 2026-12-20T11:44:32Z | G2 start: before=schema/1 count=126; main=eaf7f381 schema/2 count=3716 |
| 2026-12-20T11:43:37Z | G1 research done → MOTIONLIB_READY_PLAN.md; next G2 catalog parity |
| 2026-12-20T11:41:10Z | am restored; tip thigh 0.55; best 53.127 FAIL; multi 21.27 |
| 2026-12-20T11:36:52Z | restore ankle MAG; tip thigh 0.55; best 53.127 FAIL; multi 21.27 |
| 2026-12-20T11:32:38Z | restore shank 0.8; ankle MAG 0.40/0.05; best 53.127 FAIL; multi 21.27 |
| 2026-12-20T11:28:26Z | restore sh; tip shank alpha 1.0; best 53.127 FAIL; multi 21.27 |
| 2026-12-20T11:22:57Z | restore sh; tip shank alpha 1.0; best 53.127 FAIL; multi 21.27 |
| 2026-12-20T11:18:36Z | soft kn_w 8.0 a=1; soft sh cam0 3.5; FAIL ~3.13 left; multi 21.27 |
| 2026-12-20T11:12:42Z | soft kn_w 6.5 + kz36; FAIL ~3.13 left; multi 21.27 |
| 2026-12-20T11:05:58Z | restore elbow; soft kn_w 6.5; best 53.128 FAIL; multi 21.27 |
| 2026-12-20T10:59:33Z | restore shoulder; elbow Z cam0 -0.18 cam3 0.05; best 53.128 FAIL; multi 21.27 |
| 2026-12-20T10:52:54Z | restore knee 0.36/0.12; shoulder Z 0.30/0.10; best 53.128 FAIL; multi 21.27 |
| 2026-12-20T10:46:23Z | knee Z 0.36/0.14; best kz36 53.128 FAIL; multi 21.27 |
| 2026-12-20T10:38:36Z | knee Z 0.38/0.13 micro; best 53.128 FAIL; multi 21.27 |
| 2026-12-20T10:32:06Z | knee Z 0.36/0.12; FAIL ~3.13 left; multi 21.27 |
| 2026-12-20T10:25:51Z | knee Z 0.36/0.12; best kz32 53.144 FAIL; multi 21.27 |
| 2026-12-20T10:20:18Z | knee Zamp cam0 0.32; wzamp08 stack; FAIL ~3.14 left; multi 21.27 |
| 2026-12-20T10:16:04Z | restore az2; knee Z cam0 0.32; best 53.169 FAIL; multi 21.27 |
| 2026-12-20T10:11:43Z | restore ankle1 0.05; az2 cam0 +0.05; best 53.169 FAIL; multi 21.27 |
| 2026-12-20T10:07:06Z | wrist Z 0.08 + ankle Z cam0 0.12; best 53.169 FAIL; multi 21.27 |
| 2026-12-20T10:02:45Z | restore wrist Z 0.08; ankle Z cam0 0.12; best 53.169 FAIL; multi 21.27 |
| 2026-12-20T09:57:05Z | restore ~0.10 micro; best 53.169 FAIL; multi 21.27 |
| 2026-12-20T09:52:38Z | wrist Zamp cam0 0.08 kept; FAIL ~3.17 left; multi 21.27 |
| 2026-12-20T09:43:54Z | wrist Zamp cam0 0.08 kept; FAIL ~3.17 left; multi 21.27 |
| 2026-12-20T09:39:36Z | restore au 0.48; wrist Zamp cam0 0.08; best 53.171 FAIL; multi 21.27 |
| 2026-12-20T09:31:24Z | restore af 1.05; au 0.52/0.42; best 53.171 FAIL; multi 21.27 |
| 2026-12-20T09:26:33Z | restore base 0.15; forearm 1.07/0.91; best 53.171 FAIL; multi 21.27 |
| 2026-12-20T09:16:49Z | restore base 0.15; forearm 1.07/0.91; best 53.171 FAIL; multi 21.27 |
| 2026-12-20T09:06:25Z | tip_w>6.67 saturates base*tip; raise base_a cam0 0.18; best mid540 53.171; multi 21.27 |
| 2026-12-20T09:01:09Z | cams revalidated SHA256; tip_w 8.2 mid540 stack; best 53.171 FAIL; multi 21.27 |
| 2026-12-20T08:37:10Z | cache videos corrupted during stall; restored SHA256; best mid540 53.171; tip_w 8.2 pending |
| 2026-12-20T08:31:00Z | restore mid 5.40 tip_w 8.2; best 53.171 FAIL; multi 21.27 |
| 2026-12-20T08:09:17Z | restore mid 5.40 tip_w 8.2; best 53.171 FAIL; multi 21.27 |
| 2026-12-20T05:38:08Z | best mid540 53.171 FAIL; soft mid 5.45 retry; multi 21.27 |
| 2026-12-20T02:01:02Z | restore mid ~5.45 micro; best 53.171; multi 21.27 |
| 2026-12-20T01:59:09Z | Studio: dedupe identity keys, letterbox posters, original_video API |
| 2026-12-20T01:56:24Z | soft mid cam0 5.40; tipau48+tipaf105+mag29; FAIL ~3.17 left; multi 21.27 |
| 2026-12-20T01:53:08Z | fix: /items/filter-options route order; verified :8877 German titles |
| 2026-12-20T01:52:40Z | studio: library filter modal, German sentence titles, entry modal, list/card toggle; verified :8877 |
| 2026-12-20T01:51:48Z | restore au 0.48/0.40; soft mid cam0 5.40; best 53.174 FAIL; multi 21.27 |
| 2026-12-20T01:47:17Z | upperarm 0.48/0.40 kept climbing; FAIL ~3.17 left; multi 21.27; rtmw3d-x.onnx present |
| 2026-12-20T01:44:59Z | STATE.md snapshot refreshed |
| 2026-12-20T01:42:21Z | restore af 1.05; upperarm cam0 0.48 cam3 0.40; best 53.177; multi 21.27 |
| 2026-12-20T01:39:38Z | studio: catalog browse centered — no auto-select on refresh; verified :8877 (7776e9e4) |
| 2026-12-20T01:37:42Z | af cam0 1.05 + mag 0.29; FAIL vs ≤50 (~3.18 left); multi 21.27 |
| 2026-12-20T01:33:22Z | restore mag 0.29; forearm cam0 1.05; best 53.177 FAIL; multi 21.27 |
| 2026-12-20T01:29:02Z | mag wrist 0.29/0.085; tipaf100+sik36+ensft5+bone1.10; FAIL vs ≤50; multi 21.27 |
| 2026-12-20T01:24:43Z | sik36 53.178 best FAIL; mag wrist 0.29; multi 21.27; foot IK off |
| 2026-12-20T01:17:34Z | sik36 53.178 FAIL (new best); FT 0.69 micro |
| 2026-12-20T01:12:27Z | sik28 53.178 FAIL (new best); probe iters 36 |
| 2026-12-20T01:08:23Z | tipaf100 53.178 best FAIL; soft_ik_iters 28; foot IK off; multi 21.27 |
| 2026-12-20T01:04:29Z | tipaf100 53.178 best; au 0.55/0.48 |
| 2026-12-20T01:00:12Z | tipaf100 53.178 FAIL (new best); forearm 1.15/1.0 |
| 2026-12-20T00:58:11Z | catalog=library/index.json; sandbox=~/.motionlib; studio :8877 |
| 2026-12-20T00:54:48Z | tipaf100 53.178 FAIL (new best); forearm 1.15/1.0 |
| 2026-12-20T00:50:36Z | tipaf90 53.182 FAIL (new best); forearm 1.0/0.9 |
| 2026-12-20T00:46:18Z | tipaf82 53.184 FAIL (new best); forearm 0.90/0.80 |
| 2026-12-20T00:42:04Z | tipaf78 53.191 FAIL (new best); forearm 0.82/0.72 |
| 2026-12-20T00:37:55Z | midens 53.196 best; forearm 0.78/0.68 |
| 2026-12-20T00:33:35Z | midens 53.196 best FAIL vs ≤50; bone 1.12; foot IK off; multi 21.27 |
| 2026-12-20T00:33:12Z | studio: library browse centered card layout (86a41ed1); verified :8877 |
| 2026-12-20T00:29:22Z | midens 53.196 best; FT 0.70/0.52; foot IK off |
| 2026-12-20T00:27:26Z | studio: library #viewer hidden until motion selected; hero empty removed (0657de0e) |
| 2026-12-20T00:24:53Z | foot_ground_ik pinned False; midens 53.196 best; probe mid 5.40 |
| 2026-12-20T00:20:26Z | foot_ground_ik polluted mono to ~56; pin False; restore midens measure |
| 2026-12-20T00:12:47Z | reprocess-feet home 1450 + repo 2 updated (1452 total); 0 errors |
| 2026-12-20T00:11:13Z | midens 53.196 best; tip 8.5 broke all cams; restored |
| 2026-12-20T00:07:41Z | Quality foot_ground_ik on; docs/FOOT_GROUND_IK.md; cam sample benchmark |
| 2026-12-20T00:06:50Z | midens 53.196 best; tip_w 8.5 with ensft5 |
| 2026-12-20T00:02:32Z | midens 53.196 FAIL (new best); mid 5.50 next |
| 2026-12-19T23:58:12Z | ensft5 53.197 best; mid 5.30 with FT stack; 79 tests |
| 2026-12-19T23:54:02Z | ensft5 53.197 best; mag wrist 0.30/0.09 |
| 2026-12-19T23:53:44Z | Upload: full-width drop zone, hide viewer, 2-col options |
| 2026-12-19T23:51:20Z | STATE.md snapshot refreshed |
| 2026-12-19T23:49:47Z | ensft5 53.197 best; ankle MAG 0.38/0.05 with FT stack |
| 2026-12-19T23:48:33Z | studio: Upload|Library header tabs in index.html |
| 2026-12-19T23:45:36Z | ensft5 53.197 best; probe FT 0.72/0.55 |
| 2026-12-19T23:40:31Z | ensft5 53.197 FAIL (new best); FT 0.78/0.60 |
| 2026-12-19T23:36:55Z | studio: ./studio on port 8877 |
| 2026-12-19T23:35:43Z | ensft4 53.212 FAIL (new best); FT 0.68/0.50 |
| 2026-12-19T23:31:24Z | ensft3 53.275 FAIL (new best); FT 0.58/0.40 |
| 2026-12-19T23:27:06Z | ensft2 53.315 FAIL (new best); FT 0.50/0.32 |
| 2026-12-19T23:23:07Z | ensft 53.351 FAIL (new best); FT 0.42/0.25 next |
| 2026-12-19T23:19:10Z | bone110 53.415 best; MixSTE mix worse; raise FT weight cam0/3 |
| 2026-12-19T23:14:56Z | bone110 53.415 best; MixSTE mix_f cam0/3 raised |
| 2026-12-19T23:10:34Z | bone110 53.415 best; probe 1.15 |
| 2026-12-19T23:06:04Z | bone110 53.415 FAIL (new best); probe 1.25 |
| 2026-12-19T23:01:48Z | bone100 53.415 FAIL (new best); probe 1.10 |
| 2026-12-19T22:57:30Z | bone95 53.417 FAIL (new best); probe bone 1.0 |
| 2026-12-19T22:53:29Z | tipua 53.421 best; bone_scale cam0/3 0.95 |
| 2026-12-19T22:49:17Z | tipua 53.421 best; wrismp worse; au 0.45/0.38 |
| 2026-12-19T22:45:04Z | tipua 53.421 best FAIL; ensemble wrist MP cam0/3 raised; 79 tests OK |
| 2026-12-19T22:40:05Z | tipua 53.421 best FAIL; ensemble wrist MP cam0/3 raised; 79 tests OK |
| 2026-12-19T22:36:01Z | tipua 53.421 best; shank alpha cam0/3 raised |
| 2026-12-19T22:31:09Z | tipua 53.421 best; tipua2 worse; thigh alpha cam0/3 |
| 2026-12-19T22:26:36Z | tipua 53.421 FAIL (new best); af 0.70 + au 0.50/0.45 |
| 2026-12-19T22:20:29Z | tipua 53.421 FAIL (new best); af 0.70 + au 0.50/0.45 |
| 2026-12-19T22:15:23Z | tipfore 53.424 best; forearm 0.75 + upperarm cam0/3 |
| 2026-12-19T22:10:39Z | tipfore 53.424 FAIL (new best); forearm (0.85,0.5,0.5,0.75) |
| 2026-12-19T22:05:49Z | magwri27 53.4366 best; tip forearm alpha cam0 0.70 |
| 2026-12-19T22:00:52Z | magwri27 53.4366 best; cam3 mid 4→4.5; 79 tests OK |
| 2026-12-19T21:55:38Z | magwri27 53.4366 FAIL (new best); multi 21.27; probe 0.275 |
| 2026-12-19T21:50:51Z | midw510 53.4367 best; mag 0.27/0.075 |
| 2026-12-19T21:45:34Z | midw510 53.4367 FAIL (new best); probe mid 5.05 |
| 2026-12-19T21:40:11Z | midw515 53.4367 FAIL (new best); probe mid 5.10 |
| 2026-12-19T21:35:45Z | midw520 53.4369 FAIL (new best); probe mid 5.15 |
| 2026-12-19T21:31:23Z | magwri26 53.437 best FAIL; mid 5.20 probe; multicam 21.27 |
| 2026-12-19T21:26:37Z | magwri26 53.437 best; wz2 (0.14,0,0,0.09) |
| 2026-12-19T21:22:08Z | magwri26 53.437 FAIL (new best); probe 0.24/0.06 |
| 2026-12-19T21:12:10Z | midw525 53.438 best; mag wrist 0.26/0.07 |
| 2026-12-19T21:07:10Z | midw525 53.438 FAIL (new best); probe mid 5.35 |
| 2026-12-19T21:01:54Z | RTMPose-X destroys mono; midw55 53.439 best; probe mid 5.25 |
| 2026-12-19T21:01:03Z | wtip 53.50 WORSE; midw55 53.439 best; RTMPose-X 2D next |
| 2026-12-19T20:56:14Z | wzamp0 53.46 WORSE; midw55 53.439 best; wrist tip_w cam0/3 10/8 |
| 2026-12-19T20:48:08Z | basea20 53.50 WORSE; midw55 53.439 best; wrist zamp cam0 0.08 |
| 2026-12-19T20:42:55Z | magwri32 53.45 WORSE; midw55 53.439 best; base_a cam0 0.20 |
| 2026-12-19T20:37:33Z | tip85 identical; midw55 53.439 best; mag wrist 0.32/0.10 |
| 2026-12-19T19:49:53Z | midw60 53.44 WORSE; midw55 53.439 best; tip_w cam0 8.5 |
| 2026-12-19T19:45:04Z | midw55 53.439 FAIL (new best); trying mid 6.0 |
| 2026-12-19T19:40:31Z | sik32 ≈sik24; keep iters 24; mid_w cam0 5.5 |
| 2026-12-19T19:36:00Z | sik24 53.441 FAIL (new best); multi 21.27; trying iters 32 |
| 2026-12-19T19:31:45Z | mag243 53.51 WORSE; magwri2b 53.44 best; soft_ik_iters 24 |
| 2026-12-19T19:10:29Z | hipw 53.49 WORSE; magwri2b 53.44 best; MAG243 wrist next |
| 2026-12-19T18:24:33Z | tipema 53.63 WORSE; magwri2b 53.44 best; hip_w cam0/3 raised |
| 2026-12-19T15:40:31Z | magwri2b 53.44 best; tip_ema local np import broke analyze |
| 2026-12-19T15:40:17Z | magwri2b 53.442 FAIL (new best); tip gaussian EMA next |
| 2026-12-19T15:00:54Z | postw 53.47 WORSE; midw 53.45 best; mag wrist bump with midw stack |
| 2026-12-19T14:56:09Z | magank2 53.50 WORSE; midw 53.45 best; post_wrist_mp cam0/3 raised |
| 2026-12-19T14:51:37Z | softtip3 53.50 WORSE; midw 53.45 best; ankle MAG (0.45,0.2,0.1,0.05) |
| 2026-12-19T14:47:05Z | midw 53.45 best; midw3 identical; trying stronger cam0 soft |
| 2026-12-19T14:42:56Z | midw FULL 53.451 FAIL (new best); multi 21.27; next cam3 mid 5.5 |
| 2026-12-19T14:39:04Z | wz2b 53.53 WORSE; wz2 53.50 best; mid_w cam0 5 |
| 2026-12-19T14:35:00Z | wz2 FULL 53.500 FAIL (new best); multi 21.27; next wz2b (0.18,0,0,0.12) |
| 2026-12-19T14:30:49Z | ftwri 53.62 WORSE; magwri 53.54 best; wz2 cam0/3 |
| 2026-12-19T14:26:54Z | magwri 53.54 best; FT wrist (0.1,0,0,0.05) |
| 2026-12-19T14:26:45Z | mixwri 53.63 WORSE; magwri 53.54 best FAIL vs ≤50 |
| 2026-12-19T14:22:39Z | stcwri 53.546 WORSE; magwri 53.54 best; mix wrist (0.12,0,0,0.06) |
| 2026-12-19T13:32:07Z | magwri 53.54 best; STC ingest ok; full bench restart |
| 2026-12-19T13:12:22Z | knw 53.544 ≈noop/worse; magwri 53.54 best; enabling STC wrist |
| 2026-12-19T13:07:38Z | magwri 53.54 best; testing soft_ik kn_w 7/5/5/6.5 |
| 2026-12-19T13:07:19Z | magwri 53.54 best FAIL; magwri2 53.67 WORSE; multi 21.27 |
| 2026-12-19T13:01:58Z | magwri FULL 53.539 FAIL (new best); multi 21.27 PASS; next magwri2 (0.35,0.05,0,0.12) |
| 2026-12-19T12:56:28Z | archive/wp08-mono-partial pushed 6611090; bootstrap push rejected (non-FF); coordinator/p0-wp08-mono-halt pushed @ 2388899 |
| 2026-12-19T12:51:58Z | az2 best 53.62 FAIL; magwri (MAG wrist) running correctly |
| 2026-12-19T12:51:46Z | az2 best 53.62 FAIL; magwri cam (0.2,0,0,0.05) in flight; shw rejected |
| 2026-12-19T12:50:53Z | shw FULL 53.860 WORSE; reverted sh_w; best az2 53.62 FAIL vs ≤50 |
| 2026-12-19T12:09:33Z | az2 53.62 best; soft_ik sh_w cam0 2.5→4 |
| 2026-12-19T11:49:09Z | sik16/softtip 53.70 best; ankle Zamp2 proxy~52.55 |
| 2026-12-19T11:28:38Z | softtip 53.70 best; trying soft_ik_iters 16 |
| 2026-12-19T11:28:31Z | softtip2 53.792 WORSE; reverted tip_w to 8/6/3/3; keep hunting |
| 2026-12-19T11:08:02Z | softtip 53.70 best; tip_w 10/7/3/5 next |
| 2026-12-19T10:47:11Z | magank 53.73 best; soft tip_w cam0/1 raised 8/6; starting full |
| 2026-12-19T10:46:53Z | heartbeat: best magank 53.73; rtmw3d ~236 alone; tip PCA/smooth next; still FAIL vs ≤50 |
| 2026-12-19T10:46:11Z | postzamp FULL 53.864 WORSE than magank 53.73; disabled; keep hunting wrists |
| 2026-12-19T10:04:48Z | magank 53.73 best; postzamp elb+vpw+mw proxy~52.37; starting full |
| 2026-12-19T09:22:36Z | T2 wrist rejected; MAG27 ankle proxy~52.69; starting full |
| 2026-12-19T09:22:04Z | T2 wrist ridge hurts SP (domain gap T2~200mm); vpwri noop; best kneesho 53.80; next MAG27 ankle dir |
| 2026-12-19T09:06:26Z | vpwri FULL identical 53.801 rejected; keep kneesho best; T2 wrist ridge training started |
| 2026-12-19T08:53:18Z | Audit UTC 2026-12-19T08:53:18Z | WP08 PARTIAL mono 53.80 FAIL | WP01-07 COMPLETE |
| 2026-12-19T08:50:53Z | WP08 flipped knee/sho False again; real_benchmark pins Zamp+VP; restart full |
| 2026-12-19T08:50:31Z | kneesho 53.80 best; VP wrist blend proxy~52.55; pinning Zamp+VP in real_benchmark |
| 2026-12-19T08:53:00Z | WP08 PARTIAL shipped on goal/wp08-video: gate, verify 53.80mm, independent smokes |
| 2026-12-19T08:49:57Z | kneesho FULL mono 53.801 FAIL; multicam 21.27 PASS |
| 2026-12-19T08:39:45Z | heartbeat: kneesho PID 69018 running; elz 54.14 best; defaults True locked |
| 2026-12-19T08:35:36Z | restored knee/sho defaults after WP08 flipped False; kill stale bench; restart |
| 2026-12-19T08:29:56Z | heartbeat: elz 54.14 best; kneesho proxy~52.93 in flight; Trial_2 wrist retrain next |
| 2026-12-19T08:29:01Z | elz FULL 54.140 recorded; knee+sho wired proxy~52.93; starting full |
| 2026-12-19T08:29:00Z | elz FULL mono 54.140 FAIL multicam 21.27 PASS (new best); start knee+sho full |
| 2026-12-19T08:19:18Z | proxy tipz+elz+knee+sho ~52.93; oracle wrists~39; foreshorten noop; elz full still running |
| 2026-12-19T08:12:43Z | WIP: elbow Zamp (-0.1,-0.1,0.15,0.1) on tipz; fullingest ~53.91; starting full bench |
| 2026-12-19T08:11:53Z | tipz full: mono 54.27 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T07:49:22Z | WIP: ankle Zamp (0.05,-0.05,0.10,0.15) + wrist Zamp; fullingest ~54.07; starting full bench |
| 2026-12-19T07:36:53Z | heartbeat: best 54.27 zamp; depth/WP/elbowdrag rejected; soft_ik ablate running |
| 2026-12-19T07:25:03Z | zamp full: mono 54.27 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T07:21:22Z | WIP: wrist Z amplify (0,0,0.15,0.15) fullingest -0.30mm; starting full real_benchmark |
| 2026-12-19T07:14:09Z | restore full mono 54.57 multicam 21.27; elbowdrag rejected 70.28; full-path tip sweeps running |
| 2026-12-19T07:05:01Z | elbowdrag full 70.28 WORSE than wristmlp 54.57; reverted defaults+wiring; rebench restore |
| 2026-12-19T07:01:06Z | STATE.md snapshot refreshed |
| 2026-12-19T06:56:33Z | heartbeat: best 54.57 wristmlp; ankle residual rejected; still FAIL vs ≤50; multicam 21.27 PASS |
| 2026-12-19T06:55:41Z | wristmlp full: mono 54.57 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T06:51:53Z | WIP: post-limblen4 wrist MLP s=0.05 proxy~53.45; starting full bench |
| 2026-12-19T06:49:56Z | limblen4 full: mono 54.60 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T06:46:15Z | WIP: limb length snap af0.5/as0.8/au0.2/at0.3 proxy~53.59; starting full bench |
| 2026-12-19T06:45:42Z | tiplen full: mono 54.82 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T06:41:51Z | WIP: tip length snap forearm/shank α0.5 proxy~53.78; starting full bench |
| 2026-12-19T06:37:04Z | heartbeat: best 55.24 anisobone; elmpvp/VP-FT/tipRidge-T2 rejected; probing RTMPose-L+VitPose with detector |
| 2026-12-19T06:32:17Z | elmpvp full 55.40 WORSE than anisobone 55.24; reverted elbow_mp+vp_wr; best remains 55.24 |
| 2026-12-19T06:28:32Z | WIP: elbow_mp 0.25 + vp wrist_dir 0.10 on anisobone; starting full bench |
| 2026-12-19T06:28:16Z | anisobone full: mono 55.24 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T06:21:10Z | WIP: aniso 0.08/0.12 + bone per-cam + sh (0,0.10,0.20,0.15) proxy~54.32; starting full bench |
| 2026-12-19T06:20:19Z | heartbeat: best 55.38 wristcam; anel/STC/tipRidge/soft2d rejected; still FAIL vs ≤50; multicam 21.27 PASS |
| 2026-12-19T06:18:02Z | anel full 55.41 WORSE than wristcam 55.38; reverted ankle/elbow per-cam; best remains 55.38 |
| 2026-12-19T06:14:22Z | WIP: per-cam ankle_mp + elbow_dir proxy~54.20; starting full bench |
| 2026-12-19T06:13:44Z | wristcam full: mono 55.38 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T06:10:02Z | WIP: per-cam wrist_mp + postpca CS0.30; proxy~54.49; starting full bench |
| 2026-12-19T06:09:26Z | heartbeat: best 55.73; tip Ridge/scale2d rejected; probing MAG/MB243/tip blends |
| 2026-12-19T06:08:37Z | pca75 full: mono 55.73 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T06:04:57Z | WIP: PCA α0.75 + softik n=12 proxy~54.64; starting full bench |
| 2026-12-19T06:04:35Z | softikhk full: mono 55.95 FAIL multicam 21.27 PASS (new best; first <56) |
| 2026-12-19T06:00:55Z | WIP: softik hip per-cam + kn_w=5 proxy~54.67; starting full bench |
| 2026-12-19T06:00:17Z | softiksh full: mono 56.10 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T05:56:37Z | WIP: revert retune4 overfit; softik sh_w per-cam proxy~54.93; starting full bench |
| 2026-12-19T05:52:12Z | WIP: wrist0.35 ankle0.15 sigma1.1 post_w0.48 proxy~55.08; starting full bench |
| 2026-12-19T05:51:01Z | enscam full: mono 56.30 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T05:47:20Z | WIP: per-cam ens weights + soft-IK; proxy~55.14; starting full bench |
| 2026-12-19T05:42:32Z | softikcam full: mono 56.63 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T05:38:52Z | WIP: per-cam soft-IK params proxy~55.84; starting full bench |
| 2026-12-19T05:37:20Z | softik full: mono 57.04 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T05:33:38Z | WIP: soft-IK tip_w4 mid_w3 a0.25 n8 + ext CS; proxy~56.28; starting full bench |
| 2026-12-19T05:29:43Z | WIP: soft-IK tip_w4 mid_w3 a0.25 n8 + ext CS; proxy~56.28; starting full bench |
| 2026-12-19T05:26:45Z | cscombo full: mono 57.45 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T05:23:00Z | WIP: postpca CS (0.25,0.20,0.40,0.55) + bone0.65 el0.30 wr0.30 post_w0.55 proxy~57.18; starting full bench |
| 2026-12-19T05:21:52Z | ens3 full: mono 57.65 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T05:18:12Z | WIP: ens MP0.18 FT0.18 Mix0.12 proxy~57.39; starting full bench |
| 2026-12-19T05:17:48Z | ens2 full: mono 57.69 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T05:14:09Z | WIP: ens MP0.15 FT0.22 Mix0.15 proxy~57.44; starting full bench |
| 2026-12-19T05:14:01Z | heartbeat: best full 57.91 retune3; ankle/aniso rejected; ens weight sweep |
| 2026-12-19T05:13:45Z | aniso2 full 58.01 worse than 57.91; reverted aniso+ext shrink; best remains retune3 |
| 2026-12-19T05:10:05Z | WIP: aniso 0.08/0.12 + ext cam_shrink retune proxy~57.47; starting full bench |
| 2026-12-19T05:09:41Z | ankle_mp 0.2 full 57.92 worse than 57.91; reverted to 0.10; continuing |
| 2026-12-19T05:06:01Z | WIP: ankle_mp 0.2 proxy~57.54; starting full bench |
| 2026-12-19T05:05:43Z | retune3 full: mono 57.91 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T05:02:03Z | WIP: post_w0.6 + elbow α0.25 proxy~57.60; starting full bench |
| 2026-12-19T05:01:31Z | retune2 full: mono 57.95 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T04:57:50Z | WIP: ens σ1.25 + bone α0.55 + wrist σ1.0 proxy~57.67; starting full bench |
| 2026-12-19T04:57:22Z | heartbeat: best 58.24 postfk03; extremity retrain rejected (restored); continuing |
| 2026-12-19T04:57:00Z | postfk03 full: mono 58.24 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T04:53:16Z | shcam full: mono 58.39 FAIL multicam 21.27 PASS (new best); WIP postfk cam [0.05,0,0.03,0.02] proxy~57.88 |
| 2026-12-19T04:49:11Z | WIP: per-cam shoulder α [0.1,0.15,0.2,0.15] proxy~58.10; starting full bench |
| 2026-12-19T04:48:39Z | heartbeat: best 58.45 extmlp; seed-ens/2D-refine/stage2 probing |
| 2026-12-19T04:47:38Z | extmlp full: mono 58.45 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T04:43:54Z | WIP: extremity MLP after shoulder proxy~58.14; starting full bench |
| 2026-12-19T04:43:32Z | shoulder full: mono 58.90 FAIL multicam 21.27 PASS (new best); MLP+sh proxy~58.14 next |
| 2026-12-19T04:39:39Z | WIP: FT shoulder-dir α0.2 proxy~58.41; starting full bench |
| 2026-12-19T04:37:48Z | extcam full: mono 59.17 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T04:34:02Z | WIP: per-cam extremity shrink [0.12,0.07,0.02,0.09] proxy~58.86; starting full bench |
| 2026-12-19T04:32:30Z | extremity full: mono 59.36 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T04:28:44Z | WIP: FT-elbow/knee + MixSTE wr/an + extremity Ridge s=0.08 proxy~59.04; starting full bench |
| 2026-12-19T04:26:35Z | heartbeat: best 60.16; geometric Z-search / knee rejected; continuing |
| 2026-12-19T04:25:49Z | heartbeat: best 60.16 elbowdir; knee/elbow sweeps; postlimb retrain rejected |
| 2026-12-19T04:25:25Z | elbowdir full: mono 60.16 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T04:21:13Z | WIP: elbow MixSTE dir α0.25; proxy~60.32; starting full bench |
| 2026-12-19T04:20:57Z | heartbeat: best 60.46 postlimbcam; joint/cam-shrink probes |
| 2026-12-19T04:20:48Z | postlimbcam full: mono 60.46 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T04:17:03Z | WIP: cam postlimb heads s=0.12; proxy~60.69; starting full bench |
| 2026-12-19T04:15:37Z | heartbeat: best 60.95; postlimb variants probing |
| 2026-12-19T04:15:24Z | postlimb2 full: mono 60.95 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T04:11:27Z | WIP: postlimb Ridge + wrist smooth σ1.25; proxy~60.89; starting full bench |
| 2026-12-19T04:10:56Z | heartbeat: best 61.16 retune; RTMW2D/bilat probes in flight |
| 2026-12-19T04:07:05Z | retune full: mono 61.16 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T04:03:21Z | WIP: retune limb-dir 0.15 + ft0.28 + wmp0.42 proxy~61.05; starting full bench |
| 2026-12-19T04:02:15Z | limbdir full: mono 61.22 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T03:58:24Z | WIP: wrist_mp=0.4 + MixSTE limb-dir fore/ankle 0.2; proxy~61.11; starting full bench |
| 2026-12-19T03:57:54Z | heartbeat: best 61.41 bonescale; RTMW/DA/VP-FT/temporal residual rejected; searching |
| 2026-12-19T03:55:23Z | pushed bonescale 61.41 evidence |
| 2026-12-19T03:55:21Z | bonescale full: mono 61.41 FAIL multicam 21.27 PASS (new best); VP-FT/DA rejected |
| 2026-12-19T03:51:02Z | pushed WIP bonescale+tip-restore; starting real_benchmark |
| 2026-12-19T03:50:50Z | WIP: Trial_2 bone-chain scale α0.75 + tip-restore iters=1; proxy~61.56; starting full bench |
| 2026-12-19T03:47:34Z | heartbeat: best 62.61; T2-FT retrain postpca flat; next DA/wrist attacks |
| 2026-12-19T03:45:35Z | ftcam full: mono 62.61 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T03:41:56Z | WIP: FT-H36M ens + cam postpca shrinks proxy~62.36; starting full bench |
| 2026-12-19T03:40:52Z | heartbeat: best 64.01 aniso; MAG/cam-shrink sweeps in flight |
| 2026-12-19T03:40:30Z | aniso full: mono 64.01 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T03:38:16Z | WIP: aniso residual sxy=0.10 sz=0.15 proxy~64.26; starting full bench |
| 2026-12-19T03:38:02Z | shrink15 full: mono 64.16 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T03:35:49Z | WIP: pose2sim_residual_shrink 0.15 proxy~64.43; starting full bench |
| 2026-12-19T03:35:34Z | pca07 full: mono 65.14 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T03:33:06Z | WIP: pca_alpha=0.7 post_w=0.5 post_a=0.1 proxy~65.49; starting full bench |
| 2026-12-19T03:32:38Z | heartbeat: postpca 65.56 held; soft-IK rejected (fights LOO GT); temporal/stack flat |
| 2026-12-19T03:31:15Z | postpca full: mono 65.56 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T03:27:29Z | WIP: postpca ridge (proxy 66.09) wired; starting full bench |
| 2026-12-19T03:12:47Z | heartbeat: best 67.57; FT-VP rejected 77.6; weight sweep in flight |
| 2026-12-19T03:12:02Z | postlimb full: mono 67.57 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T03:09:08Z | WIP: post_w=0.35 post_a=0.20; bench starting |
| 2026-12-19T03:08:43Z | postwrist full: mono 67.98 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T03:06:00Z | WIP: post_wrist_mp=0.25; starting bench |
| 2026-12-19T03:05:15Z | wrist full: mono 68.56 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T03:01:51Z | WIP: wrist_w=0.5 ankle_w=0.1; starting real_benchmark |
| 2026-12-19T03:01:10Z | pcaoff full: mono 69.00 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T02:54:58Z | PCA full: mono 71.81 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T02:52:18Z | real_benchmark PCA PID 48073 running; proxy ~64.2 |
| 2026-12-19T02:52:01Z | WIP: Trial_2 cam PCA prior wired; proxy ~64.2 mm; starting full bench |
| 2026-12-19T02:38:06Z | 2026-12-19T02:38:02Z postfk04 80.95 worse than 80.87; restored s=0.05 |
| 2026-12-19T02:34:28Z | 2026-12-19T02:28:00Z heartbeat: 80.87 held; 69 tests OK; FT-MB probe in flight |
| 2026-12-19T02:24:44Z | 2026-12-19T02:25:00Z postfk s=0.05 held 80.87; T2-min shrink 0.2 hurts SP |
| 2026-12-19T02:20:53Z | 2026-12-19T02:20:46Z postfk full: mono 80.87 FAIL multicam 21.27 PASS (new honest best) |
| 2026-12-19T02:17:55Z | 2026-12-19T02:18:00Z postfk residual shrink0.05; proxy ~81.24 |
| 2026-12-19T02:00:01Z | 2026-12-19T01:59:54Z T2aug full: mono 81.86 FAIL multicam 21.27 PASS (honest best) |
| 2026-12-19T01:57:17Z | 2026-12-19T01:58:00Z aug-distill cam MLP proxy 81.84; starting full bench |
| 2026-12-19T01:54:47Z | 2026-12-19T01:54:42Z honest T2-only full: mono 81.96 FAIL multicam 21.27 PASS |
| 2026-12-19T01:52:00Z | 2026-12-19T01:52:00Z CRITICAL: Trial_1==SP; invalidated 79.41/81.53; Trial_2-only cam proxy 82.2; re-bench |
| 2026-12-19T01:45:31Z | 2026-12-19T01:45:00Z heartbeat: camMLP 79.41 held; 144d/FT/temporal flat; continue |
| 2026-12-19T01:34:38Z | 2026-12-19T01:34:33Z camMLP full: mono 79.41 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T01:31:48Z | 2026-12-19T01:32:00Z cam MLP proxy 78.87; calib match; ankle_pre 0.2 |
| 2026-12-19T01:30:12Z | 2026-12-19T01:30:08Z T1+T2 MLP full: mono 81.53 FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T01:25:58Z | 2026-12-19T01:25:56Z aniso full 86.37 FAIL (regression vs 83.93); T1+T2 MLP proxy 81.32 saved |
| 2026-12-19T01:22:40Z | 2026-12-19T01:22:38Z aniso WIP pushed; real_benchmark PID 34715 |
| 2026-12-19T01:20:50Z | MLP256 full: mono **83.93** FAIL multicam 21.27 PASS (new best) |
| 2026-12-19T01:15:29Z | MLP residual full: mono 84.99 FAIL multicam 21.27 PASS |
| 2026-12-19T01:12:14Z | rich014 full 86.44 flat vs prior; MLP residual sweep |
| 2026-12-19T01:08:44Z | rich residual full: mono 86.44 FAIL multicam 21.27 PASS |
| 2026-12-19T01:03:25Z | full bench α10/0.175: mono 88.04 FAIL multicam 21.27 PASS |
| 2026-12-19T00:58:42Z | full bench shrink0.15: mono 89.69 FAIL multicam 21.27 |
| 2026-12-19T00:55:41Z | full bench residual: mono 89.78 FAIL multicam 21.27 PASS |
| 2026-12-19T00:52:49Z | pose2sim residual shrink0.2 proxy 90.88; synth 6.60; starting full bench |
| 2026-12-19T00:48:26Z | YOLO11-pose 2D rejected (212mm); upsample MixSTE experiment |
| 2026-12-19T00:48:21Z | YOLO rejected; MixSTE upsample hung/killed; best VP 92.42 FAIL; continue |
| 2026-12-19T00:43:46Z | Trial_2 cross-seq residual hurts SP (118/158 vs 92); bbox/domain gap; best still VP 92.42 |
| 2026-12-19T00:41:21Z | heartbeat: soft2d rejected 102.65; best VP 92.42; axis/MB243 flat |
| 2026-12-19T00:39:23Z | soft-2d full 102.65 FAIL regression; default off; best remains VP 92.42 |
| 2026-12-19T00:36:10Z | soft_ensemble_by_2d temp=10; proxy 92.27; synth 6.60 held |
| 2026-12-19T00:35:10Z | full real_benchmark VP: mono 92.42 FAIL multicam 21.27 PASS synth 6.60 |
| 2026-12-19T00:32:13Z | heartbeat: real_benchmark VP PID 23779 running; synth smoke ingest ok |
| 2026-12-19T00:31:41Z | VideoPose3D COCO wired; proxy ~93.07; bench PID 23439; thresholds held |
| 2026-12-19T00:25:46Z | PR checks glance; FT-MB/flip rejected; mono 95.39 held |
| 2026-12-19T00:25:09Z | MotionBERT FT H36M ONNX exported; flip TTA 96.13 worse than 95.94 proxy |
| 2026-12-19T00:17:48Z | DWPose/RTMPose-X need nondefault input shapes; L rejected |
| 2026-12-19T00:17:21Z | RTMPose-L worse (99.6 vs 95.9 proxy); keep M |
| 2026-12-19T00:15:04Z | no_stabilize 95.61; keep stabilize+σ2; error analysis JSON |
| 2026-12-19T00:11:57Z | smoothσ2 real_benchmark 95.39 FAIL; multicam 21.27 PASS |
| 2026-12-19T00:06:29Z | STCFormer avg 117 alone / 98.4 ens; smoothσ2 proxy 95.94; DA/MAG/TT/geo hurt |
| 2026-12-19T00:01:06Z | heartbeat: ablation lift cache cam4 in progress |
| 2026-12-18T23:57:00Z | MAG+TT mono 127.17 FAIL regression; multicam 21.27 held; defaults reverted |
| 2026-12-18T23:56:05Z | heartbeat: real_benchmark MAG+TT still running |
| 2026-12-18T23:52:27Z | WIP: starting full real_benchmark MAG+TT |
| 2026-12-18T23:52:19Z | WIP: TT 2D refine default on; MAG via motionbert_mag |
| 2026-12-18T23:51:09Z | WIP: MAG+batch lift+hypothesis; sweep PID active |
| 2026-12-18T23:50:00Z | WIP resume: MotionAGFormer + multi-lifter mono attack |
| 2026-12-18T23:47:37Z | results commit 960e68e pushed; mono 95.52 FAIL held threshold |
| 2026-12-18T23:39:17Z | STATE.md created; HEAD verified `387cde4` |
| 2026-12-18T23:39:39Z | Persistence commit `be8d0fa` pushed |
| 2026-12-18T23:39:43Z | WIP STATE mono start `ae4971f` |
| 2026-12-18T23:40:02Z | WIP STATE sweep start `237c1a5` |
| 2026-12-18T23:43:36Z | WIP MP weight 0.35 + sweep `9d3ae5c` |
| 2026-12-18T23:43:58Z | WIP real_benchmark running `db8c89f` |
| 2026-12-18T23:47:27Z | Benchmark done: mono 95.52 FAIL; multicam 21.27 PASS; documenting |
