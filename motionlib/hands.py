"""Map MediaPipe hand landmarks onto exportable finger chains attached to wrists.

MotionLib core skeleton stays 20 body joints. Finger data is stored as:
- observations.json hands (raw landmarks)
- motion package hands.json with 21 landmarks/side in world metres
- optional retarget map into named finger bones for compatible rigs
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .rig import N, unit

# MediaPipe hand: 21 landmarks. Wrist=0, thumb 1-4, index 5-8, middle 9-12,
# ring 13-16, pinky 17-20.
FINGER_NAMES = [
    "Wrist",
    "ThumbCMC",
    "ThumbMCP",
    "ThumbIP",
    "ThumbTip",
    "IndexMCP",
    "IndexPIP",
    "IndexDIP",
    "IndexTip",
    "MiddleMCP",
    "MiddlePIP",
    "MiddleDIP",
    "MiddleTip",
    "RingMCP",
    "RingPIP",
    "RingDIP",
    "RingTip",
    "PinkyMCP",
    "PinkyPIP",
    "PinkyDIP",
    "PinkyTip",
]

HAND_PARENTS = [
    -1,
    0,
    1,
    2,
    3,
    0,
    5,
    6,
    7,
    0,
    9,
    10,
    11,
    0,
    13,
    14,
    15,
    0,
    17,
    18,
    19,
]

BODY_WRIST = {"Left": N.index("LeftHand"), "Right": N.index("RightHand")}


def hand_to_world(
    hand_xyz: list[list[float]],
    wrist_world: np.ndarray,
    forearm_world: np.ndarray,
    image_w: float,
    image_h: float,
    side: str,
) -> np.ndarray:
    """Place normalized image hand landmarks into body world metres at the wrist."""
    lm = np.asarray(hand_xyz, float)
    if lm.shape != (21, 3):
        raise ValueError("Expected 21 hand landmarks")
    # Build a local hand frame from wrist→middle MCP and palm normal proxy
    wrist_img = lm[0, :2]
    mid_img = lm[9, :2]
    scale_img = max(1e-3, float(np.linalg.norm(mid_img - wrist_img)))
    # Approximate metres from forearm length (~0.26)
    forearm_len = float(np.linalg.norm(wrist_world - forearm_world)) or 0.26
    scale = (0.09 * forearm_len / 0.26) / scale_img
    # Image: x right, y down → world: align palm roughly with forearm direction
    forward = unit(wrist_world - forearm_world)
    up = np.array([0.0, 1.0, 0.0])
    right = unit(np.cross(up, forward))
    if np.linalg.norm(right) < 0.2:
        right = unit(np.array([1.0 if side.startswith("Left") else -1.0, 0.0, 0.0]))
    up = unit(np.cross(forward, right))
    local = np.zeros((21, 3))
    for i, p in enumerate(lm):
        dx = (p[0] - lm[0, 0]) * image_w * scale
        dy = (p[1] - lm[0, 1]) * image_h * scale
        dz = -p[2] * image_w * scale  # MediaPipe hand z toward camera
        local[i] = wrist_world + right * dx - up * dy + forward * dz
    local[0] = wrist_world
    return local


def map_frame_hands(
    frame: dict[str, Any],
    body_pts: np.ndarray,
    image_size: tuple[int, int] | None = None,
) -> dict[str, Any]:
    """Convert one observations frame's hands into world finger chains."""
    w, h = image_size or (1, 1)
    out = {}
    for hand in frame.get("hands") or []:
        side = hand.get("side") or hand.get("Handedness", "Left")
        if isinstance(side, str) and side.lower().startswith("r"):
            key = "Right"
        else:
            key = "Left"
        wrist_i = BODY_WRIST[key]
        forearm_i = wrist_i - 1
        try:
            world = hand_to_world(
                hand["xyz"],
                body_pts[wrist_i],
                body_pts[forearm_i],
                float(w),
                float(h),
                key,
            )
        except (KeyError, ValueError, TypeError):
            continue
        out[key] = dict(
            names=[f"{key}{n}" for n in FINGER_NAMES],
            parents=HAND_PARENTS,
            positions=world.round(6).tolist(),
            score=float(hand.get("score", 0)),
        )
    return out


def build_hands_track(
    tracks: list[dict],
    body_pts: np.ndarray,
    image_size: tuple[int, int] | None = None,
) -> dict[str, Any]:
    """Full-clip finger export structure for hands.json."""
    frames = []
    for i, fr in enumerate(tracks or []):
        mapped = map_frame_hands(
            fr, body_pts[min(i, len(body_pts) - 1)], image_size=image_size
        )
        frames.append(mapped)
    return dict(
        version="0.5",
        finger_names=FINGER_NAMES,
        parents=HAND_PARENTS,
        frames=frames,
        note="Finger chains attached to LeftHand/RightHand; not part of the 20-joint FK core.",
    )


def fingers_to_retarget_map(hands_frame: dict[str, Any]) -> dict[str, list[float]]:
    """Flat name→position map for StoryPipe / external finger bones."""
    result = {}
    for side, data in hands_frame.items():
        for name, pos in zip(data["names"], data["positions"]):
            result[name] = pos
    return result
