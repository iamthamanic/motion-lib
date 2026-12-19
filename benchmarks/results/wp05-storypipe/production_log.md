# StoryPipe production log — run R20261219T075534Z-61f9f0

- Command: `storypipe render /Users/halteverbotsocialmacpro/Downloads/storypipe/katulu-series/episodes/WP05_MOTIONLIB.plan.json --project /Users/halteverbotsocialmacpro/Downloads/storypipe/katulu-series`
- Engine: storypipe 0.8.1 @ 0bf6f16f1b4d6d1363f41e6919ac4ebcf0518987
- Started (UTC): 2026-12-19T07:55:34.448953Z  ·  Final status: **ok**
- Steps: 16  ·  Summed step time: 94.50 s

## Stage summary

| Stage | Steps | Time (s) | Cache hits | Misses/invalidated | Forced | Warnings | Failed |
|---|---|---|---|---|---|---|---|
| validate | 2 | 65.11 | 0 | 0 | 0 | 1 | 0 |
| plan | 4 | 0.02 | 0 | 0 | 0 | 2 | 0 |
| voice | 1 | 0.01 | 1 | 0 | 0 | 0 | 0 |
| align | 1 | 23.77 | 0 | 1 | 0 | 0 | 0 |
| compile | 1 | 0.00 | 0 | 0 | 0 | 1 | 0 |
| storyboard | 2 | 2.14 | 0 | 1 | 0 | 0 | 0 |
| render | 2 | 2.05 | 1 | 1 | 0 | 0 | 0 |
| mix | 1 | 0.32 | 0 | 1 | 0 | 1 | 0 |
| encode | 1 | 0.86 | 0 | 1 | 0 | 0 | 0 |
| verify | 1 | 0.23 | 0 | 0 | 0 | 0 | 0 |

## Steps

| # | Stage | Step | Function | Reason | Status | ms | Outputs | Notes |
|---|---|---|---|---|---|---|---|---|
| 14 | validate | library | `storypipe.library.Library.validate` | required | ok | 64161 |  |  |
| 16 | validate | episode | `storypipe.episode.load_episode` | required | warning | 950 |  | canon: purpose=benchmark, series first/last-line canon not enforced (not an episode) |
| 21 | plan | director | `storypipe.director.make_plan` | required | ok | 1 | runs/WP05_MOTIONLIB/R20261219T075534Z-61f9f0/plan.json (2729 B, aad5dfd3a2) |  |
| 24 | plan | action_coverage_planned | `storypipe.coverage.planned_coverage` | required | warning | 1 | runs/WP05_MOTIONLIB/R20261219T075534Z-61f9f0/action_coverage_planned.json (314 B, 90e3a7b169) | direction text without actions: block B1 |
| 28 | plan | preflight | `storypipe.preflight.preflight` | required | warning | 10 | runs/WP05_MOTIONLIB/R20261219T075534Z-61f9f0/preflight.json (10095 B, 66df527411) | not final-ready: draft/substituted assets in use (preview/candidate output only) |
| 31 | plan | resolve_assets | `storypipe.director.required_asset_ids` | required | ok | 9 |  |  |
| 37 | voice | L1 | `storypipe.voice.VoiceEngine.line` | cache_hit | cached | 6 | runs/WP05_MOTIONLIB/R20261219T075534Z-61f9f0/voice/L1.wav (77244 B, fbb843d2f3) |  |
| 44 | align | L1 | `storypipe.align.align_line` | cache_miss | ok | 23771 |  |  |
| 49 | compile | timeline | `storypipe.timeline.compile_timeline` | required | warning | 1 | runs/WP05_MOTIONLIB/R20261219T075534Z-61f9f0/timeline.json (3057 B, ee108a45a8) | duration 1.58s outside target 30-45s |
| 54 | storyboard | render_mid_frames | `storypipe.render.render_frames` | cache_miss | ok | 2083 |  |  |
| 56 | storyboard | contact_sheet | `storypipe.review.storyboard` | required | ok | 54 | runs/WP05_MOTIONLIB/R20261219T075534Z-61f9f0/review/storyboard.png (84363 B, 4259e465c1) |  |
| 60 | render | S1 | `storypipe.render.render_frames` | cache_miss | ok | 2043 |  |  |
| 62 | render | tail_black | `storypipe.render.render_frames` | cache_hit | ok | 3 |  |  |
| 69 | mix | dialogue_mix_loudnorm | `storypipe.audio.loudnorm` | cache_miss | warning | 323 | runs/WP05_MOTIONLIB/R20261219T075534Z-61f9f0/audio/mix.wav (304044 B, 26e97205e7) | integrated loudness -21.4 LUFS off target |
| 75 | encode | h264_aac_faststart | `storypipe.render.encode` | cache_miss | ok | 860 | runs/WP05_MOTIONLIB/R20261219T075534Z-61f9f0/deliver/WP05_MOTIONLIB_preview_candidate.mp4 (163549 B, c4b2b27bff) |  |
| 81 | verify | ffprobe_decode | `storypipe.render.verify_mp4` | required | ok | 227 |  |  |

## Warnings

- [validate/episode] canon: purpose=benchmark, series first/last-line canon not enforced (not an episode)
- [plan/action_coverage_planned] direction text without actions: block B1
- [plan/preflight] not final-ready: draft/substituted assets in use (preview/candidate output only)
- [compile/timeline] duration 1.58s outside target 30-45s
- [mix/dialogue_mix_loudnorm] integrated loudness -21.4 LUFS off target
