"""Review flags. Contacts in image space must never be treated as physical grips."""

import numpy as np


def audit(pts, fps, tracks):
    steps = np.linalg.norm(np.diff(pts, axis=0), axis=-1).max(1)
    jumps = (np.flatnonzero(steps * fps > 8) + 1).tolist()
    below = np.flatnonzero(pts[:, [14, 15, 18, 19], 1].min(axis=1) < -0.05).tolist()
    warnings = {}
    for hand, side in [(7, "left"), (11, "right")]:
        axis = pts[:, 2] - pts[:, 0]
        v = pts[:, hand] - pts[:, 0]
        t = np.clip((v * axis).sum(1) / np.maximum(1e-6, (axis * axis).sum(1)), 0, 1)
        inside = np.linalg.norm(v - axis * t[:, None], axis=1) < 0.115
        warnings[side] = np.flatnonzero(inside).tolist()
    return dict(
        jump_frames=jumps,
        below_floor=below,
        wrist_torso_overlap=warnings,
        cut_frames=[j for j, t in enumerate(tracks or []) if t.get("cut")],
    )


def image_contacts(tracks):
    result = []
    for j, track in enumerate(tracks or []):
        if not track.get("object"):
            continue
        x, y, w, h = track["object"]
        for hand in track.get("hands", []):
            indices = [
                k
                for k, (u, v, _) in enumerate(hand["xyz"])
                if x <= u <= x + w and y <= v <= y + h
            ]
            if len(indices) >= 3:
                result.append(
                    dict(
                        type="image_overlap_only",
                        frame=j,
                        side=hand["side"],
                        landmarks=indices,
                    )
                )
    return result
