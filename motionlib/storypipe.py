"""StoryPipe / Katulu-ready export path and render pipeline hooks.

Does not modify StoryPipe project files automatically. Emits a review package
with clips, actions, events, plus optional render manifest for external runners.

Channel / action kind enums are taken from StoryPipe episode_plan.v3.schema.json
(inspected locally). Do not invent pose names — callers must supply inventory values.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .core import get, read, save, story, validate
from .retarget import clip

# From storypipe/src/storypipe/schemas/episode_plan.v3.schema.json (events.channel)
STORYPIPE_CHANNELS = frozenset(
    {
        "body",
        "camera_zoom",
        "clip",
        "contact",
        "cut_to_black",
        "effect",
        "expression",
        "hand",
        "hold",
        "look",
        "pose",
        "prop",
        "sfx",
        "view",
    }
)

# From the same schema (block.actions.kind)
STORYPIPE_ACTION_KINDS = frozenset(
    {
        "camera",
        "effect",
        "expression",
        "gesture",
        "look",
        "movement",
        "other",
        "pose",
        "prop",
        "sound",
        "static",
    }
)


def export_katulu_bundle(
    key: str,
    actor: str,
    line: str,
    *,
    mapping: dict | Path | None = None,
    pose_value: str | None = None,
    channel: str = "pose",
    out_dir: Path | None = None,
) -> dict[str, Any]:
    """Build a Katulu-ready fragment: single pose event and/or timed clip keys."""
    path = get(key)
    validate(path)
    m = read(path / "manifest.json")
    bundle: dict[str, Any] = {
        "motionlib_id": key,
        "title": m["title"],
        "fps": m["fps"],
        "frames": m["frames"],
        "status": "needs_visual_approval",
        "actions": [],
        "events": [],
        "clips": {},
        "review": {},
        "render": {
            "hook": "storypipe.render_preview",
            "inputs": {
                "motion_glb": "motion.glb",
                "motion_json": "motion.json",
                "preview_mp4": "preview.mp4",
            },
            "notes": (
                "Merge clips into Rig clips, actions into block actions, "
                "events into shot events. Run StoryPipe preflight + visual render. "
                "Pose names in examples are not a guarantee of Katulu inventory."
            ),
        },
    }
    if channel not in STORYPIPE_CHANNELS:
        raise ValueError(
            f"Unknown StoryPipe channel {channel!r}; allowed: {sorted(STORYPIPE_CHANNELS)}"
        )
    if pose_value:
        frag = story(key, actor, line, pose_value, channel=channel)
        for ev in frag["events"]:
            if ev.get("channel") not in STORYPIPE_CHANNELS:
                raise ValueError(f"Invalid event channel {ev.get('channel')!r}")
        for act in frag["actions"]:
            if act.get("kind") not in STORYPIPE_ACTION_KINDS:
                raise ValueError(f"Invalid action kind {act.get('kind')!r}")
        bundle["actions"].extend(frag["actions"])
        bundle["events"].extend(frag["events"])
    if mapping is not None:
        if not isinstance(mapping, dict):
            mapping = json.loads(Path(mapping).read_text(encoding="utf8"))
        clip_frag = clip(path, mapping, actor, line)
        bundle["clips"].update(clip_frag["clips"])
        bundle["actions"].extend(clip_frag["actions"])
        bundle["events"].extend(clip_frag["events"])
        bundle["review"] = clip_frag["review"]
    # Face blendshape retarget hints when observations exist
    obs_path = path / "observations.json"
    if obs_path.exists():
        obs = read(obs_path)
        faces = [f.get("face") for f in obs if f.get("face")]
        if faces:
            bundle["face_retarget"] = {
                "frames_with_blendshapes": len(faces),
                "sample_keys": sorted(faces[0].keys())[:12],
                "channel": "face_blendshapes",
                "status": "needs_rig_mapping",
            }
    if out_dir is not None:
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        save(out_dir / "storypipe-fragment.json", bundle)
        # Copy canonical refs for render hook consumers
        for name in ("motion.glb", "motion.json", "preview.mp4", "manifest.json"):
            src = path / name
            if src.exists():
                (out_dir / name).write_bytes(src.read_bytes())
        bundle["render"]["package_dir"] = str(out_dir.resolve())
    return bundle


def render_hook_manifest(key: str | None = None, path: Path | None = None) -> dict[str, Any]:
    """Describe how an external StoryPipe/Katulu runner should consume this motion."""
    if path is None:
        path = get(key)
        validate(path)
    m = read(path / "manifest.json")
    return {
        "pipeline": [
            "validate_motionlib_package",
            "merge_actions_events_clips",
            "storypipe_preflight",
            "visual_render_review",
            "human_approval",
        ],
        "package": str(path),
        "id": key or path.name,
        "fps": m["fps"],
        "frames": m["frames"],
        "quality": m.get("quality"),
        "acceptance": {
            "storypipe_render": "open — requires visual approval",
            "blender_export": "pass if glb/bvh validate",
        },
    }
