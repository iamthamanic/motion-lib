"""Executed only by Blender in a separate process."""

import json
import math
import sys
from pathlib import Path

import bpy

src, dst = map(Path, sys.argv[-2:])
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
if src.suffix.lower() == ".glb":
    import struct

    with src.open("rb") as f:
        f.seek(12)
        size = struct.unpack("<I", f.read(4))[0]
        f.read(4)
        doc = json.loads(f.read(size))
    if any("uri" in a for key in ["buffers", "images"] for a in doc.get(key, [])):
        raise ValueError("Embedded GLB only")
    # MotionLib writes uniformly spaced animation keys in seconds.
    if doc.get("asset", {}).get("generator") == "MotionLib" and doc.get("animations"):
        data = doc["accessors"][doc["animations"][0]["samplers"][0]["input"]]
        rate = (data["count"] - 1) / (data["max"][0] - data["min"][0])
        if 1 <= rate <= 240.01:
            sc.render.fps = round(rate)
            sc.render.fps_base = round(rate) / rate
    bpy.ops.import_scene.gltf(filepath=str(src))
elif src.suffix.lower() == ".bvh":
    bpy.ops.import_anim.bvh(filepath=str(src), global_scale=0.01, update_scene_fps=True)
else:
    bpy.ops.import_scene.fbx(filepath=str(src), use_image_search=False)
rig = next(
    o
    for o in sc.objects
    if o.type == "ARMATURE" and o.animation_data and o.animation_data.action
)
start, end = rig.animation_data.action.frame_range
fps = sc.render.fps / sc.render.fps_base
sc.frame_start = math.floor(start + 0.0001)
sc.frame_end = math.ceil(end - 0.0001)
if dst.suffix == ".fbx":
    bpy.ops.export_scene.fbx(
        filepath=str(dst),
        add_leaf_bones=False,
        bake_anim_use_all_actions=False,
        bake_anim_simplify_factor=0.0,
        bake_anim_use_nla_strips=False,
    )
else:
    bones = {b.name.split(":")[-1].lower(): b for b in rig.pose.bones}
    names = "Hips Spine Neck Head LeftShoulder LeftArm LeftForeArm LeftHand RightShoulder RightArm RightForeArm RightHand LeftUpLeg LeftLeg LeftFoot LeftToeBase RightUpLeg RightLeg RightFoot RightToeBase".lower().split()
    if set(names) - set(bones):
        raise ValueError("Rig lacks " + str(set(names) - set(bones)))
    step = max(1, math.ceil(fps / 30 - 1e-6))
    if end - start > 60 * fps:
        raise ValueError("Max 60s")
    points = []
    for i in range(sc.frame_start, sc.frame_end + 1, step):
        sc.frame_set(i)
        row = []
        for name in names:
            x, y, z = rig.matrix_world @ bones[name].head
            row.append([x, z, -y])
        points.append(row)
    dst.write_text(json.dumps(dict(points=points, fps=fps / step)))
