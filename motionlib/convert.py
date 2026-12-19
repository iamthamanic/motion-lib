"""Executed only by Blender in a separate process.

Supports multi-clip extraction: every Action on every Armature is exported when
the destination is a directory. A single .json destination keeps legacy
first-active-action behaviour for backward compatibility.
"""

import json
import math
import sys
from pathlib import Path

import bpy

import re

ML_JOINTS = (
    "Hips Spine Neck Head LeftShoulder LeftArm LeftForeArm LeftHand "
    "RightShoulder RightArm RightForeArm RightHand LeftUpLeg LeftLeg LeftFoot "
    "LeftToeBase RightUpLeg RightLeg RightFoot RightToeBase"
).split()

_BONE_ALIASES = {
    "hips": "Hips", "hip": "Hips", "pelvis": "Hips", "root": "Hips",
    "spine": "Spine", "spine1": "Spine", "spine2": "Spine", "chest": "Spine",
    "neck": "Neck", "head": "Head",
    "leftshoulder": "LeftShoulder", "rightshoulder": "RightShoulder",
    "leftarm": "LeftArm", "rightarm": "RightArm",
    "leftforearm": "LeftForeArm", "rightforearm": "RightForeArm",
    "lefthand": "LeftHand", "righthand": "RightHand",
    "leftupleg": "LeftUpLeg", "rightupleg": "RightUpLeg",
    "leftleg": "LeftLeg", "rightleg": "RightLeg",
    "leftfoot": "LeftFoot", "rightfoot": "RightFoot",
    "lefttoebase": "LeftToeBase", "righttoebase": "RightToeBase",
}


def map_bone_name(name: str) -> str | None:
    raw = name.split(":")[-1]
    low = raw.casefold()
    side_l = low.endswith(".l") or low.endswith("_l") or ".l" in low.split("-")[-1]
    side_r = low.endswith(".r") or low.endswith("_r") or ".r" in low.split("-")[-1]
    s = re.sub(r"[_\-\s\.]+", "", low)
    s = re.sub(r"^def", "", s)
    if s in _BONE_ALIASES:
        return _BONE_ALIASES[s]
    for alias, joint in _BONE_ALIASES.items():
        if s.endswith(alias) or alias in s:
            return joint
    # Blender / Quaternius DEF- prefix rigs
    quat = [
        ("hips", "Hips"),
        ("spine", "Spine"),
        ("neck", "Neck"),
        ("head", "Head"),
        ("shoulder", ("LeftShoulder", "RightShoulder")),
        ("upperarm", ("LeftArm", "RightArm")),
        ("forearm", ("LeftForeArm", "RightForeArm")),
        ("hand", ("LeftHand", "RightHand")),
        ("upleg", ("LeftUpLeg", "RightUpLeg")),
        ("thigh", ("LeftUpLeg", "RightUpLeg")),
        ("leg", ("LeftLeg", "RightLeg")),
        ("shin", ("LeftLeg", "RightLeg")),
        ("foot", ("LeftFoot", "RightFoot")),
        ("toe", ("LeftToeBase", "RightToeBase")),
    ]
    for key, target in quat:
        if key in s:
            if isinstance(target, tuple):
                if side_l:
                    return target[0]
                if side_r:
                    return target[1]
            return target
    return None

src, dst = map(Path, sys.argv[-2:])
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
suffix = src.suffix.lower()

if suffix == ".glb":
    import struct

    with src.open("rb") as f:
        f.seek(12)
        size = struct.unpack("<I", f.read(4))[0]
        f.read(4)
        doc = json.loads(f.read(size))
    if any("uri" in a for key in ["buffers", "images"] for a in doc.get(key, [])):
        raise ValueError("Embedded GLB only")
    if doc.get("asset", {}).get("generator") == "MotionLib" and doc.get("animations"):
        data = doc["accessors"][doc["animations"][0]["samplers"][0]["input"]]
        rate = (data["count"] - 1) / (data["max"][0] - data["min"][0])
        if 1 <= rate <= 240.01:
            sc.render.fps = round(rate)
            sc.render.fps_base = round(rate) / rate
    bpy.ops.import_scene.gltf(filepath=str(src))
elif suffix in (".gltf",):
    bpy.ops.import_scene.gltf(filepath=str(src))
elif suffix == ".bvh":
    bpy.ops.import_anim.bvh(filepath=str(src), global_scale=0.01, update_scene_fps=True)
elif suffix == ".blend":
    bpy.ops.wm.open_mainfile(filepath=str(src))
else:
    bpy.ops.import_scene.fbx(filepath=str(src), use_image_search=False)

def bone_lookup(rig):
    out = {}
    for b in rig.pose.bones:
        joint = map_bone_name(b.name)
        if joint and joint not in out:
            out[joint] = b
    return out


def sample_action(rig, action, fps):
    if rig.animation_data is None:
        rig.animation_data_create()
    rig.animation_data.action = action
    start, end = action.frame_range
    sc.frame_start = math.floor(start + 0.0001)
    sc.frame_end = math.ceil(end - 0.0001)
    duration = sc.frame_end - sc.frame_start
    if duration > 60 * fps:
        raise ValueError("Max 60s")
    bones = bone_lookup(rig)
    missing = [j for j in ML_JOINTS if j not in bones]
    if missing:
        raise ValueError("Rig lacks " + str(missing))
    step = max(1, math.ceil(fps / 30 - 1e-6))
    points = []
    for i in range(sc.frame_start, sc.frame_end + 1, step):
        sc.frame_set(i)
        row = []
        for name in ML_JOINTS:
            x, y, z = rig.matrix_world @ bones[name].head
            row.append([x, z, -y])
        points.append(row)
    return dict(
        name=action.name, points=points, fps=fps / step,
        frames=len(points), armature=rig.name,
    )


def iter_armature_actions():
    armatures = [o for o in sc.objects if o.type == "ARMATURE"]
    if not armatures:
        raise ValueError("No armature found")
    seen = set()
    for rig in armatures:
        actions = []
        if rig.animation_data and rig.animation_data.action:
            actions.append(rig.animation_data.action)
        if rig.animation_data and rig.animation_data.nla_tracks:
            for track in rig.animation_data.nla_tracks:
                for strip in track.strips:
                    if strip.action and strip.action.name not in {a.name for a in actions}:
                        actions.append(strip.action)
        bone_names = {b.name for b in rig.data.bones}
        for act in bpy.data.actions:
            if act.name in {a.name for a in actions}:
                continue
            for fc in act.fcurves:
                if 'pose.bones["' in fc.data_path:
                    bname = fc.data_path.split('pose.bones["', 1)[1].split('"]', 1)[0]
                    if bname in bone_names:
                        actions.append(act)
                        break
        if not actions:
            actions = list(bpy.data.actions) or []
        for act in actions:
            key = (rig.name, act.name)
            if key in seen:
                continue
            seen.add(key)
            yield rig, act


fps = sc.render.fps / sc.render.fps_base

if dst.suffix == ".fbx":
    rig = next(
        o for o in sc.objects
        if o.type == "ARMATURE" and o.animation_data and o.animation_data.action
    )
    bpy.ops.export_scene.fbx(
        filepath=str(dst), add_leaf_bones=False,
        bake_anim_use_all_actions=False, bake_anim_simplify_factor=0.0,
        bake_anim_use_nla_strips=False,
    )
elif dst.suffix == ".json" and not dst.is_dir():
    try:
        rig = next(
            o for o in sc.objects
            if o.type == "ARMATURE" and o.animation_data and o.animation_data.action
        )
        clip = sample_action(rig, rig.animation_data.action, fps)
    except StopIteration:
        rig, act = next(iter_armature_actions())
        clip = sample_action(rig, act, fps)
    dst.write_text(json.dumps(dict(points=clip["points"], fps=clip["fps"], name=clip["name"])))
else:
    out_dir = dst if dst.is_dir() else dst.parent / (dst.stem + "_clips")
    out_dir.mkdir(parents=True, exist_ok=True)
    clips = []
    errors = []
    for rig, act in iter_armature_actions():
        try:
            clip = sample_action(rig, act, fps)
            safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in act.name)[:80]
            file = out_dir / f"{safe or 'clip'}.json"
            file.write_text(json.dumps(clip))
            clips.append(dict(name=act.name, file=file.name, frames=clip["frames"], fps=clip["fps"]))
        except Exception as e:
            errors.append(dict(action=act.name, armature=rig.name, error=str(e)))
    index = dict(source=str(src), clip_count=len(clips), clips=clips, errors=errors, fps=fps)
    (out_dir / "index.json").write_text(json.dumps(index, indent=2))
    if dst.suffix == ".json":
        dst.write_text(json.dumps(index, indent=2))
    if not clips:
        raise ValueError("No clips extracted: " + json.dumps(errors)[:500])
