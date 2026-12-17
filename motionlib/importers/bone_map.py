"""Map arbitrary humanoid bone names onto MotionLib's fixed 20-joint hierarchy.

Purpose: retarget foreign skeletons (Mixamo, CMU, Quaternius, ACCAD) to N/P/OFFSETS.
Location: motionlib/importers/bone_map.py
"""

from __future__ import annotations

import re
from typing import Iterable

from ..rig import N

ALIASES: dict[str, str] = {
    "hips": "Hips", "hip": "Hips", "pelvis": "Hips", "root": "Hips",
    "centre": "Hips", "center": "Hips", "armature": "Hips",
    "spine": "Spine", "spine1": "Spine", "spine2": "Spine", "spine3": "Spine",
    "chest": "Spine", "abdomen": "Spine", "torso": "Spine",
    "spine01": "Spine", "spine02": "Spine",
    "neck": "Neck", "neck1": "Neck", "head": "Head", "headtop_end": "Head",
    "leftshoulder": "LeftShoulder", "rightshoulder": "RightShoulder",
    "leftcollar": "LeftShoulder", "rightcollar": "RightShoulder",
    "lclavicle": "LeftShoulder", "rclavicle": "RightShoulder",
    "leftarm": "LeftArm", "rightarm": "RightArm",
    "leftupperarm": "LeftArm", "rightupperarm": "RightArm",
    "luparm": "LeftArm", "ruparm": "RightArm",
    "leftforearm": "LeftForeArm", "rightforearm": "RightForeArm",
    "leftlowerarm": "LeftForeArm", "rightlowerarm": "RightForeArm",
    "llowarm": "LeftForeArm", "rlowarm": "RightForeArm",
    "lefthand": "LeftHand", "righthand": "RightHand",
    "lwrist": "LeftHand", "rwrist": "RightHand",
    "leftupleg": "LeftUpLeg", "rightupleg": "RightUpLeg",
    "leftthigh": "LeftUpLeg", "rightthigh": "RightUpLeg",
    "lhipjoint": "LeftUpLeg", "rhipjoint": "RightUpLeg",
    "leftleg": "LeftLeg", "rightleg": "RightLeg",
    "leftshin": "LeftLeg", "rightshin": "RightLeg",
    "lshin": "LeftLeg", "rshin": "RightLeg",
    "leftcalf": "LeftLeg", "rightcalf": "RightLeg",
    "leftfoot": "LeftFoot", "rightfoot": "RightFoot",
    "lankle": "LeftFoot", "rankle": "RightFoot",
    "lefttoebase": "LeftToeBase", "righttoebase": "RightToeBase",
    "lefttoe": "LeftToeBase", "righttoe": "RightToeBase",
    "ltoes": "LeftToeBase", "rtoes": "RightToeBase",
}


def normalize_bone_name(name: str) -> str:
    s = name.strip()
    if ":" in s:
        s = s.split(":")[-1]
    s = re.sub(r"[_\-\s\.]+", "", s)
    return s.casefold()


def map_bone_name(name: str) -> str | None:
    key = normalize_bone_name(name)
    if key in ALIASES:
        return ALIASES[key]
    for alias, joint in ALIASES.items():
        if key.endswith(alias) or alias in key:
            return joint
    return None


def build_index_map(bone_names: Iterable[str]) -> dict[int, int]:
    out: dict[int, int] = {}
    ml_index = {n: i for i, n in enumerate(N)}
    used: set[str] = set()
    for i, name in enumerate(bone_names):
        joint = map_bone_name(name)
        if joint and joint not in used and joint in ml_index:
            out[i] = ml_index[joint]
            used.add(joint)
    return out


def coverage(bone_names: Iterable[str]) -> dict[str, object]:
    mapped = {map_bone_name(n) for n in bone_names}
    mapped.discard(None)
    missing = [n for n in N if n not in mapped]
    return {
        "mapped": sorted(mapped),
        "missing": missing,
        "coverage": round(len(mapped) / len(N), 3),
        "ok": len(missing) <= 4,
    }
