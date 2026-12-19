# Git persistence & progress control

Binding rules for humans and agents working on MotionLib development branches (especially `feature/motion-library-bootstrap` / PR #9).

## Cadence

1. **Commit + push** to the active development branch at least every **15 minutes** when there are active changes.
2. After every **completed work package**: commit + push immediately.
3. Label unfinished intermediate commits as **WIP** (e.g. `WIP: mono ensemble weight sweep`).
4. Update root **`STATE.md`** at least every **15 minutes** and push it — including during long-running benchmarks or computations.
5. No long periods of progress that exist only locally.
6. On interruption: **resume from `STATE.md`** without waiting for user input.
7. Failed pushes: document in `STATE.md` and **retry**.

## STATE.md requirements

Record (UTC timestamps):

- Current task
- Progress (checkboxes / bullets)
- Test / benchmark results
- Errors
- Blockers
- Next step
- Push / sync log

Helper (optional): `python scripts/update_state.py --task "…" --next "…"`.

## Git safety

- Never update `git config`.
- Never force-push `main` / `master` / production branches.
- No secrets in commits (`.env`, API keys, credentials).
- Prefer Conventional Commits; use HEREDOC for commit messages.
- Development work targets the feature branch, not `main`.

## Policy notes (DoD)

- Do **not** loosen mono / multicam / synth MPJPE thresholds to manufacture PASS.
- Mixamo and Meshy remain **SKIPPED** unless policy/env explicitly changes.
- Katulu visual sign-off stays `PENDING_VISUAL_APPROVAL` until a human approves.

## Resume checklist

1. `git fetch` + rebase/pull feature branch.
2. Read `STATE.md` (current task, blockers, next step).
3. Continue the next step; keep the 15-minute commit/STATE cadence.
