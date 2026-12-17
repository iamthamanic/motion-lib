# Community Library workflow (0.9.0)

1. Capture and review locally (`motionlib import`, Studio UI).
2. `motionlib validate ID` — package must pass checksums.
3. Export shareable ZIP (no source video / observations):

```bash
motionlib community ID contrib.zip --license CC-BY-4.0 --credit "Name" --rights-confirmed
```

4. Rename to `<id>.zip` and collect in a catalog folder.
5. `motionlib index ./catalog` → write `community/index.json` (or use `community.write_catalog`).
6. Open a PR per CONTRIBUTING.md. Do not commit third-party videos or model weights.

Checklist: `python -c "from motionlib.community import workflow_checklist; print(workflow_checklist())"`
