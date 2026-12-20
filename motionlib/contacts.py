"""Real 3D contact checks between hands/feet and object geometry (not 2D overlap)."""

from __future__ import annotations

from typing import Any

import numpy as np

from .rig import N


def point_aabb_distance(point: np.ndarray, aabb_min: np.ndarray, aabb_max: np.ndarray) -> float:
    """Unsigned distance from point to axis-aligned box (0 if inside)."""
    clamped = np.minimum(np.maximum(point, aabb_min), aabb_max)
    return float(np.linalg.norm(point - clamped))


def point_sphere_distance(point: np.ndarray, center: np.ndarray, radius: float) -> float:
    return max(0.0, float(np.linalg.norm(point - center) - radius))


def penetration_aabb(point: np.ndarray, aabb_min: np.ndarray, aabb_max: np.ndarray) -> float:
    """Positive when point is inside the box (penetration depth estimate)."""
    if np.all(point >= aabb_min) and np.all(point <= aabb_max):
        return float(np.min(np.minimum(point - aabb_min, aabb_max - point)))
    return 0.0


def object_from_roi(
    box_norm: list[float],
    depth_m: float,
    width_px: float,
    height_px: float,
    thickness_m: float = 0.08,
) -> dict[str, Any]:
    """Build a coarse AABB in world metres from a normalized image ROI + depth."""
    x, y, w, h = box_norm
    # Image centre origin, Y up — match capture placement scale loosely
    scale = 0.54 / max(height_px * 0.35, 1.0)
    cx = (x + w / 2 - 0.5) * width_px * scale
    cy = (0.5 - (y + h / 2)) * height_px * scale
    hx = (w * width_px * scale) / 2
    hy = (h * height_px * scale) / 2
    center = np.array([cx, cy, depth_m])
    half = np.array([hx, hy, thickness_m / 2])
    return dict(
        type="aabb",
        min=(center - half).tolist(),
        max=(center + half).tolist(),
        center=center.tolist(),
    )


def contact_3d(
    hand_points: np.ndarray,
    obj: dict[str, Any],
    *,
    side: str,
    frame: int,
    threshold_m: float = 0.02,
) -> dict[str, Any] | None:
    """Return a contact record when any hand landmark is within threshold of the object."""
    pts = np.asarray(hand_points, float)
    kind = obj.get("type", "aabb")
    distances = []
    penetrations = []
    if kind == "sphere":
        c = np.asarray(obj["center"], float)
        r = float(obj["radius"])
        for p in pts:
            d = point_sphere_distance(p, c, r)
            distances.append(d)
            penetrations.append(max(0.0, r - float(np.linalg.norm(p - c))))
    else:
        mn = np.asarray(obj["min"], float)
        mx = np.asarray(obj["max"], float)
        for p in pts:
            distances.append(point_aabb_distance(p, mn, mx))
            penetrations.append(penetration_aabb(p, mn, mx))
    dmin = float(np.min(distances))
    pmax = float(np.max(penetrations))
    if dmin > threshold_m and pmax <= 0:
        return None
    return dict(
        type="contact_3d",
        frame=frame,
        side=side,
        distance_m=dmin,
        penetration_m=pmax,
        landmark=int(np.argmin(distances)),
        object=obj.get("id", "object"),
    )


def foot_ground_contacts(pts: np.ndarray, fps: float, height_m: float = 0.14) -> list[dict]:
    """Estimated ground contacts from foot/toe height + low horizontal speed."""
    contacts = []
    # (joint name for mask, foot idx, toe idx)
    for joint, foot, toe in (("LeftFoot", 14, 15), ("RightFoot", 18, 19)):
        y = np.minimum(pts[:, foot, 1], pts[:, toe, 1])
        xz = pts[:, [foot, toe], :][:, :, [0, 2]]
        speed = np.linalg.norm(np.gradient(xz, axis=0), axis=2).max(axis=1) * fps
        # Mono video ingest is noisy; allow moderate skate before declaring swing phase.
        near = (y < height_m) & (speed < max(0.28, 0.85 / max(fps / 24.0, 0.5)))
        contacts.extend(
            dict(joint=joint, foot=N[foot], toe=N[toe], start=int(a), stop=int(b), type="estimated_ground")
            for a, b in np.flatnonzero(np.diff(np.r_[False, near, False])).reshape(-1, 2)
            if b - a >= 2
        )
    return contacts


def ground_contact_mask(contacts: list[dict], n_frames: int, joint: str) -> np.ndarray:
    """Per-frame True when `joint` (LeftFoot / RightFoot) is in an estimated_ground interval."""
    mask = np.zeros(n_frames, dtype=bool)
    for c in contacts:
        if c.get("type") != "estimated_ground" or c.get("joint") != joint:
            continue
        mask[int(c["start"]) : int(c["stop"])] = True
    return mask


def summarize_foot_ground(pts: np.ndarray, contacts: list[dict], fps: float) -> dict[str, float]:
    """Playback honesty metrics after foot/ground correction."""
    n = len(pts)
    if n < 2:
        return dict(
            foot_contact_frames=0,
            max_foot_float_m=0.0,
            foot_skate_m=0.0,
            ground_contact_ratio=0.0,
        )
    foot_idxs = (14, 15, 18, 19)
    foot_y = pts[:, foot_idxs, 1]
    max_float = float(np.maximum(0.0, foot_y.max()))
    max_penetration = float(np.maximum(0.0, -foot_y.min()))
    max_contact_float = 0.0
    for joint, foot, toe in (("LeftFoot", 14, 15), ("RightFoot", 18, 19)):
        mask = ground_contact_mask(contacts, n, joint)
        if not mask.any():
            continue
        hi = np.maximum(pts[mask, foot, 1], pts[mask, toe, 1])
        max_contact_float = max(max_contact_float, float(np.maximum(0.0, hi.max())))
    total_contact = 0
    skate_sum = 0.0
    skate_n = 0
    for joint in ("LeftFoot", "RightFoot"):
        mask = ground_contact_mask(contacts, n, joint)
        total_contact += int(mask.sum())
        foot = 14 if joint == "LeftFoot" else 18
        xz = pts[:, foot, [0, 2]]
        step = np.linalg.norm(np.diff(xz, axis=0), axis=1)
        contact_step = mask[1:] & mask[:-1]
        if contact_step.any():
            skate_sum += float(step[contact_step].sum())
            skate_n += int(contact_step.sum())
    return dict(
        foot_contact_frames=total_contact,
        max_foot_float_m=max_float,
        max_foot_penetration_m=max_penetration,
        max_contact_float_m=max_contact_float,
        foot_skate_m=float(skate_sum / max(skate_n, 1)),
        ground_contact_ratio=float(total_contact / max(2 * n, 1)),
    )


def scan_hand_object_contacts(
    body_pts: np.ndarray,
    tracks: list[dict],
    hands_world: list[dict] | None = None,
    *,
    image_size: tuple[int, int] = (640, 480),
    threshold_m: float = 0.02,
) -> list[dict]:
    """3D contacts from ROI boxes extruded at hand depth, plus optional mesh AABBs."""
    from .quality import image_contacts

    results = []
    w, h = image_size
    for i, fr in enumerate(tracks or []):
        if not fr.get("object"):
            continue
        # Depth hint from nearer wrist
        depth = float(
            np.mean(
                [
                    body_pts[min(i, len(body_pts) - 1), N.index("LeftHand"), 2],
                    body_pts[min(i, len(body_pts) - 1), N.index("RightHand"), 2],
                ]
            )
        )
        obj = object_from_roi(fr["object"], depth, w, h)
        obj["id"] = "roi"
        # Prefer mapped finger tips when available
        hw = (hands_world[i] if hands_world and i < len(hands_world) else {}) or {}
        for side in ("Left", "Right"):
            if side in hw:
                tip_idx = [4, 8, 12, 16, 20]
                pts = np.asarray(hw[side]["positions"], float)[tip_idx]
            else:
                j = N.index(f"{side}Hand")
                pts = body_pts[min(i, len(body_pts) - 1), j][None, :]
            hit = contact_3d(pts, obj, side=side, frame=i, threshold_m=threshold_m)
            if hit:
                results.append(hit)
    # Retain 2D overlap annotations but never promote them to physical grips
    for row in image_contacts(tracks):
        row = dict(row)
        row.setdefault("type", "image_overlap_only")
        results.append(row)
    return results


def summarize_contacts(contacts: list[dict]) -> dict[str, float]:
    """Acceptance metrics for Production mode."""
    c3 = [c for c in contacts if c.get("type") == "contact_3d"]
    if not c3:
        return dict(contact_error_m=None, max_penetration_m=0.0, n_contacts=0)
    return dict(
        contact_error_m=float(np.mean([c["distance_m"] for c in c3])),
        max_penetration_m=float(np.max([c.get("penetration_m", 0) for c in c3])),
        n_contacts=len(c3),
    )
