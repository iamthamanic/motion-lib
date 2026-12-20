# MotionLib Ready Plan — Motion Library production (“perfekt” for library purpose)

**Package:** G1 Research + Gap Plan  
**Authoring UTC:** 2026-12-20T11:42:00Z  
**Branch:** `feature/motion-library-bootstrap` @ `a8c83c41`  
**PR:** [#9](https://github.com/iamthamanic/motion-lib/pull/9)  
**Compared to:** `main` @ `eaf7f381` (merge-base `da9f0739`; **79** commits on main not in feature, **167** on feature not in main)

Hard policy (binding):

- Do **not** loosen mono / multicam / synth MPJPE thresholds (`motionlib/acceptance.py` TARGETS).
- Mixamo and Meshy stay **SKIPPED** unless policy/env explicitly changes.

---

## 1. Current evidence

### 1.1 Git / integration

| Item | Value |
|---|---|
| Feature HEAD | `a8c83c41e02b8aed20204afecd3e19cf76db9553` — *fix: restore kn80 stack; probe tip thigh alpha 0.55* |
| `main` HEAD | `eaf7f38187a4f77c02344b581a16899c56aa2935` — *docs: post-merge 99% audit verdict…* |
| Working tree @ G1 | Clean tracked tree; untracked rejected bench JSONs only |
| Persistence | `docs/GIT_PERSISTENCE.md`; helper `python scripts/update_state.py` |

Feature carries Studio UX + WP08 mono-hunt commits. `main` carries the **large lawful catalog** (WP10/RC) and catalog-v2 / agent docs that this feature tip does **not** have checked out.

### 1.2 Library catalog (`library/index.json`)

| Signal | Feature branch (this tip) | `main` |
|---|---|---|
| Schema | `motionlib.library.index/1` | `motionlib.library.index/2` |
| `count` / assets | **126** | **3716** |
| On-disk `library/assets/*` dirs | **126** | **3717** (tree object on `main`) |
| `quality_status` | **126× `needs_review`** | **3498** `TECHNICALLY_VALIDATED`, **194** `PENDING_VISUAL_APPROVAL`, **24** `FAIL` |
| Categories (approx.) | cmu 123 + humanoid 2 + Demo 1 | cmu 2233, 100style 1187, accad 245, quaternius 48, +demo/humanoid |
| Enrichment fields | absent (v1 rows) | present (`body_regions`, `action_class`, `previews`, `provenance`, phases, …) |
| `library/starter-catalog.json` | **missing** | present (9 entries; `library_count` 393 in file) |
| Code: `motionlib/catalog.py` SCHEMA | `index/1` | v2 + search defaults |
| Code: `catalog_enrich.py`, `starter_catalog.py`, `catalog_integrity.py`, `catalog_quality.py`, `github_catalog.py` | **missing on tip** | present on `main` |

**Verdict:** Catalog parity is the largest Library-readiness gap. Feature tip is a **thin CMU sample catalog**; `main` already holds the RC-scale library.

Historical mid-points (for restore paths):

- `origin/goal/wp02-acquire` index: schema v1, **363** assets (accad/cmu/quaternius).
- `origin/goal/release-candidate-99` / `main`: schema v2, **3716**.

### 1.3 Quality / video recognition (honest)

| Metric | Value | Target | Status |
|---|---:|---:|---|
| Synth spatial MPJPE | 6.60 mm | ≤10 | **PASS** |
| Real mono MPJPE | **53.127 mm** | ≤50 | **FAIL** (~3.13 mm short) |
| Real multicam MPJPE | 21.27 mm | ≤25 | **PASS** |
| Mixamo | — | — | **SKIPPED** (policy) |
| Meshy | — | — | **SKIPPED** (no free key / policy) |

Evidence: `benchmarks/results/real-benchmark-2026-12-20-kn80.json` (`default.average_mm` = 53.127; `combined.mean_mm` = 21.274).  
Docs: `docs/PRODUCTION_READINESS.md`, `docs/GOAL_COMPLETION_AUDIT.md`, `docs/WP08_VIDEO_RECOGNITION.md`.  
WP08 remains **PARTIAL** — library ingest + StoryPipe unblocked; **do not** claim full video-recognition approval.

### 1.4 Studio (live check 2026-12-20)

| Check | Result |
|---|---|
| Listener | `Python` PID listening on `localhost:8877` |
| UI | `GET /` → MotionLib Studio HTML (`lang=de`) |
| `GET /items?limit=3` | OK — enriched rows (`display_title`, `thumb_poster`, `library_origin`, …) |
| `GET /items` (full) | **835** list rows (repo catalog ∪ `~/.motionlib` sandbox; not equal to index count) |
| `GET /items/filter-options` | OK — motion_kinds, tags, body_regions, quality_statuses (`needs_review` / `contact_review` / `FAIL`) |
| `GET /items/search-fields` | OK |
| Docs | `docs/STUDIO_LIBRARY.md`, `docs/FOOT_GROUND_IK.md` (feature-only vs `main`) |

Studio product surface on this branch is ahead of `main` for browse/filter UX; catalog **content** behind `main`.

### 1.5 Docs present vs missing on tip

**On tip:** `PRODUCTION_READINESS`, `GOAL_COMPLETION_AUDIT`, `LIBRARY_BOOTSTRAP`, `STUDIO_LIBRARY`, `FOOT_GROUND_IK`, `CI`, `WP08_VIDEO_RECOGNITION`, `GIT_PERSISTENCE`.

**On `main` but missing from tip (must bring for agent/library DoD):**  
`CATALOG_AGENT.md`, `WP07_STARTER.md`, `WP11_AGENT_USABILITY.md`, plus WP02/05/09–14 audit notes (`WP02_ACQUIRE`, `WP05_STORYPIPE`, `WP09`–`WP14_*`, `FINAL_RELEASE_AUDIT`).

### 1.6 CI / acceptance (from readiness matrix)

P0 acceptance, community roundtrip, GH Actions validate/process/publish — documented **PASS** in `docs/PRODUCTION_READINESS.md` / `docs/CI.md`.  
Regression claim on tip lineage: **79 OK** (3 skipped) historically; re-verify after catalog merge.

---

## 2. Prioritized actions (Library readiness)

### P0 — must close for “Motion Library ready”

| ID | Action | Why | Concrete exit |
|---|---|---|---|
| **P0.1** | **Katalog-Parität** — bring `main`’s `library/index.json` (v2, 3716) + asset tree (or sparse/git strategy) onto the integration branch without discarding Studio commits | Feature tip only has 126 `needs_review` CMU rows; agents/Studio cannot claim production catalog | ✅ **DONE (G2)** Index schema `motionlib.library.index/2`; count **3716**; quality 3498/194/24 matches main; Studio UX preserved |
| **P0.2** | Port **catalog v2 code** from `main`: `catalog_enrich.py`, `catalog_integrity.py`, `catalog_quality.py`, `starter_catalog.py`, `github_catalog.py`, and v2 `catalog.py` | Tip still emits schema `/1` | ✅ **DONE (G2)** modules present; SCHEMA `/2` |
| **P0.3** | Restore **agent docs + starter**: `docs/CATALOG_AGENT.md`, `docs/WP11_AGENT_USABILITY.md`, `docs/WP07_STARTER.md`, `library/starter-catalog.json` | Agent runbook + starter regression are part of library DoD | ✅ **DONE (G2)** docs + starter present; starter regression verify in G3 if needed |
| **P0.4** | **Honest mono status** in Studio/docs/STATE — surface FAIL 53.127 mm; never imply PRODUCTION video recognition | Prevent false “perfekt” claims | ✅ **DONE (G3)** Studio `recognition-banner`: Mono **53.127 mm FAIL**; Synth/Multicam PASS; Mixamo/Meshy SKIPPED; thresholds unchanged |
| **P0.5** | Studio QA against **merged catalog** — browse, filter modal, dedupe, preview.jpg/mp4, search synonyms, no auto-select on refresh | UX exists but was verified on thin/sandbox catalog | ✅ **DONE (G3)** :8877 QA on v2/3716 — see STATE; index-first `/items` + DE quality labels |

### P1 — strong library polish (after P0)

| ID | Action | Exit |
|---|---|---|
| **P1.1** | Map / promote quality lifecycle: when is `TECHNICALLY_VALIDATED` vs agent `PRODUCTION_READY` search default (`production_only`) | ✅ **DONE (G4)** CLI default = `--dev` / TECHNICALLY_VALIDATED; `--production` for PRODUCTION_READY gate; docs + `AGENT_RUNBOOK.md` |
| **P1.2** | Preview coverage audit on catalog assets (poster/jpg/mp4); regenerate missing previews for publishable rows | Studio cards show thumbs for ≥N% of validated assets (measure & record) |
| **P1.3** | Reconcile Studio sandbox vs git catalog docs (`STUDIO_LIBRARY.md`) with agent sparse-clone path in `CI.md` | One clear “source of truth” matrix |
| **P1.4** | Merge/cherry hygiene: fold feature Studio commits toward `main` or rebase catalog onto feature; keep PR #9 honest | CI green; no force-push `main` |
| **P1.5** | Foot-ground IK: keep bench default / documented opt-in consistent with `FOOT_GROUND_IK.md` (do not re-enable on mono hunt path without measurement) | Doc ↔ code ↔ STATE aligned |

### P2 — nice-to-have / non-blocking for library purpose

| ID | Action | Notes |
|---|---|---|
| **P2.1** | Continue mono ≤50 research on separate track | ✅ **DONE (G5 research)** — `docs/MONO_IMPROVEMENT_RESEARCH.md`; gap ~3.13 mm documented; thresholds unchanged; WP08 stays PARTIAL until measured ≤50 |
| **P2.2** | Katulu **visual** human sign-off | `PENDING_VISUAL_APPROVAL`; technical render already exists |
| **P2.3** | Optional Ollama Cloud tagging | SKIPPED without key; rule-based tags remain |
| **P2.4** | CoreML convert | SKIPPED (converter API gone) |
| **P2.5** | Dedup / license reports refresh after catalog merge | `library/reports/` honesty |

---

## 3. Out of scope (explicit)

| Item | Reason |
|---|---|
| Loosen `real_mono_mpjpe_mm` (50), multicam (25), or synth (10) | Manufactures PASS; violates DoD / `GIT_PERSISTENCE` policy |
| Enable Mixamo import as publishable | Policy / ToS / registration; stays **SKIPPED** |
| Enable Meshy paid API | No free key; budget fail-closed; stays **SKIPPED** |
| Claim “video recognition production approved” | Mono still FAIL; WP08 PARTIAL only |
| Claim Katulu artistic approval | Human visual gate still open |
| Force-push `main` / rewrite published history | Git safety |
| Commit secrets (`.env`, API keys) | Security |

---

## 4. Acceptance criteria (Goal: Motion Library “perfekt” for library purpose)

Library-purpose ready when **all** of the following hold:

1. **Catalog parity:** Integration branch serves schema **v2** index with **≈3716** lawful assets (or explicitly documented superseding count), quality distribution honest (`TECHNICALLY_VALIDATED` / `PENDING_VISUAL_APPROVAL` / `FAIL`), not 126× `needs_review` only.
2. **Agent runbook:** ✅ `docs/AGENT_RUNBOOK.md` + `docs/CATALOG_AGENT.md` + `docs/WP11_AGENT_USABILITY.md` describe search defaults, sparse clone, and CLI; CLI default matches TECHNICALLY_VALIDATED (G4).
3. **Starter catalog:** ✅ `library/starter-catalog.json` present; starter regression **9/9** (G4 evidence).
4. **Studio QA:** On catalog root = repo `library/`, Studio :8877 list/filter/detail/preview/search pass a short written checklist (no broken filter routes; German titles; no forced auto-select).
5. **Honest quality banner:** Real mono documented as **FAIL 53.127 mm** (or newer measured value); synth/multicam PASS; Mixamo/Meshy **SKIPPED**; thresholds unchanged in `acceptance.py`.
6. **CI:** ✅ Workflows present (`test.yml`, `validate-motion.yml`, `update-library-index.yml`, …); agent trigger matrix in `AGENT_RUNBOOK.md` / `CI.md` (G4).
7. **STATE.md** reflects the above; no claim of full WP08 video-recognition approval.

**Non-criteria for this Goal slice:** mono ≤50 PASS; Mixamo/Meshy enabled; Katulu visual APPROVED.

---

## 5. G2 handoff — Katalog-Parität (start immediately)

**Goal of G2:** Close **P0.1–P0.3** (catalog content + v2 modules + agent/starter docs) on `feature/motion-library-bootstrap` without losing Studio work and without force-pushing `main`.

### Suggested command sequence

```bash
cd /Users/halteverbotsocialmacpro/Desktop/arsvivai/2-DEV-PROJEKTE/motion-lib
git fetch origin
git checkout feature/motion-library-bootstrap
git status   # expect clean or only untracked bench rejects

# Inspect catalog delta before touching files
git diff --stat HEAD..main -- library/index.json motionlib/catalog.py \
  motionlib/catalog_enrich.py motionlib/catalog_integrity.py \
  motionlib/catalog_quality.py motionlib/starter_catalog.py \
  motionlib/github_catalog.py library/starter-catalog.json \
  docs/CATALOG_AGENT.md docs/WP07_STARTER.md docs/WP11_AGENT_USABILITY.md

# Preferred: merge main into feature (preserves Studio commits; brings 3716 catalog)
git merge origin/main
# If conflicts: prefer main for library/index.json + catalog_*.py + starter;
# prefer feature for motionlib/web.py, studio_items.py, STUDIO_LIBRARY.md, FOOT_GROUND_IK.md

# Alternate if merge too noisy: checkout paths from main, then fix imports/tests
# git checkout origin/main -- library/index.json library/starter-catalog.json \
#   motionlib/catalog.py motionlib/catalog_enrich.py motionlib/catalog_integrity.py \
#   motionlib/catalog_quality.py motionlib/starter_catalog.py motionlib/github_catalog.py \
#   docs/CATALOG_AGENT.md docs/WP07_STARTER.md docs/WP11_AGENT_USABILITY.md
# NOTE: assets blobs are large — ensure checkout includes library/assets from main
# (worktree evidence: /tmp/motion-lib-rc99 already has ~3717 asset dirs).

# Verify
python - <<'PY'
import json
from pathlib import Path
idx=json.loads(Path('library/index.json').read_text())
assert idx['schema']=='motionlib.library.index/2', idx['schema']
print('count', idx['count'], 'assets', len(idx['assets']))
PY
source .venv/bin/activate
python -m unittest discover -q
motionlib catalog build library   # if CLI expects rebuild after asset sync
# Studio smoke (server already on :8877 or ./studio)
curl -sS 'http://127.0.0.1:8877/items' | python -c 'import json,sys; d=json.load(sys.stdin); print(len(d) if isinstance(d,list) else d)'

python scripts/update_state.py \
  --task "G2 Katalog-Parität: merge main catalog v2 + assets onto feature" \
  --next "G3 Studio QA checklist on full catalog" \
  --note "G2 start: catalog parity from main 3716/v2" \
  --progress "G1 plan done; G2 in progress" \
  --blockers "Mono 53.127 FAIL unchanged; Mixamo/Meshy SKIPPED"
```

### Files G2 owns

| Path | Role |
|---|---|
| `library/index.json` | Must become v2 ≈3716 |
| `library/assets/**` | Asset packages from `main` |
| `library/starter-catalog.json` | Starter DoD |
| `motionlib/catalog.py` (+ enrich/integrity/quality/starter/github_catalog) | Schema v2 + search |
| `docs/CATALOG_AGENT.md`, `docs/WP07_STARTER.md`, `docs/WP11_AGENT_USABILITY.md` | Agent runbook |
| `docs/MOTIONLIB_READY_PLAN.md` | Check off P0.1–P0.3 when done |
| `STATE.md` | Cadence updates |

### G2 done when

- Tip index schema `/2`, count ≈3716, quality stats ≈ main. ✅
- Catalog modules + starter + agent docs present. ✅
- Unittest discover green (or known skips only). (see STATE / G2 commit notes)
- Commit + push feature branch (`WIP:` OK if mid-merge); update STATE. ✅

**G2 completed (UTC):** merge `origin/main` @ `eaf7f381` into `feature/motion-library-bootstrap`. Conflicts: prefer main for `catalog.py` + 2 asset manifests; keep both CLI sets (`import-finalize`/`release-manifest` + `reprocess-feet`); merge `core.py` foot-ground metrics with main `quality_status` map; combine CHANGELOG; keep feature Studio (`web.py`/`studio_items.py`/`library_search.py`/`index.html` auto-merged). Catalog before→after: **126/v1 → 3716/v2**.

### Then G3 (preview)

Studio QA checklist on full catalog + honest mono banner (P0.4–P0.5).

**G3 completed (UTC 2026-12-20T12:01Z):** Studio restarted on :8877; `/items` ≈3688 deduped rows (repo 3716 ∪ local sandbox); DE/EN search OK; filters (Bewegungsart/Region/Qualität/dates) OK; thumbs/export links OK; no auto-select emptying center; quality labels for `TECHNICALLY_VALIDATED` / `PENDING_VISUAL_APPROVAL` / `needs_review` / `contact_review` / `FAIL`; mono banner honest FAIL 53.127 mm. Perf fix: catalog list rows from index.json (mtime cache), not per-manifest enrich.

### Then G4 (next)

Agent runbook verification: `docs/CATALOG_AGENT.md` / `WP11` CLI search defaults (`production_only` vs TECHNICALLY_VALIDATED), starter-catalog regression, CI integrity gates on integration branch (P1.1 + acceptance §4 items 2–3, 6).

**G4 completed (UTC 2026-12-20T12:07Z):** Verified `catalog search|show|stats`, `validate`, starter regression **9/9**; CI workflows listed in runbook. Fixed CLI default that returned `[]` (PRODUCTION_READY=0) while **3498** TECHNICALLY_VALIDATED exist — default is now `--dev`; added `--production` + `python -m motionlib` via `__main__.py`. Docs: `docs/AGENT_RUNBOOK.md` (+ updates to CATALOG_AGENT / WP11 / CI / FORMAT).

### Then G5 (next)

Mono research only (P2.1) — does **not** block library-purpose readiness; keep thresholds; Mixamo/Meshy SKIPPED.

**G5 completed (UTC 2026-12-20T12:08Z):** Research-only package. Documented hunt-best mono **53.127 mm FAIL** (`real-benchmark-2026-12-20-kn80.json`) vs WP08 pin **53.80 mm**; ranked in-repo levers (temporal/tip EMA, backends, calibration, foot IK off for bench, multicam≠mono); explicit anti-patterns (no threshold loosen); future experiments listed. Artifact: `docs/MONO_IMPROVEMENT_RESEARCH.md`. Studio banner remains honest FAIL; library path ≠ recognition approved.

### Then G6 (Abschluss-Audit — library purpose)

Verify Goal **library-purpose** complete without claiming recognition PASS:

1. Catalog schema `/2`, count ≈3716, quality distribution honest; starter 9/9; agent runbook + CLI `--dev` default.
2. Studio :8877 QA still green on full catalog; mono banner **FAIL** (53.127 or newer measured).
3. Thresholds in `acceptance.py` unchanged; Mixamo/Meshy SKIPPED; WP08 `evaluate_video_recognition` → **PARTIAL**.
4. `STATE.md` + readiness docs agree: library ready ≠ video-recognition approved; mono research pointer → `MONO_IMPROVEMENT_RESEARCH.md`.
5. No force-push `main`; PR #9 / CI smoke as documented.

---

## 6. Traceability

| Artifact | Path |
|---|---|
| This plan | `docs/MOTIONLIB_READY_PLAN.md` |
| Live state | `STATE.md` |
| DoD matrix | `docs/PRODUCTION_READINESS.md` |
| Goal audit | `docs/GOAL_COMPLETION_AUDIT.md` |
| Studio | `docs/STUDIO_LIBRARY.md` |
| Persistence | `docs/GIT_PERSISTENCE.md` |
| Mono evidence | `benchmarks/results/real-benchmark-2026-12-20-kn80.json` |
| Mono research (G5) | `docs/MONO_IMPROVEMENT_RESEARCH.md` |
