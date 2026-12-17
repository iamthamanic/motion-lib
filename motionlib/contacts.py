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
    """Estimated ground contacts from foot height + low velocity (existing heuristic)."""
    contacts = []
    for j in [15, 19]:
        near = (pts[:, j, 1] < height_m) & (
            np.linalg.norm(np.gradient(pts[:, j], axis=0), axis=1) * fps < 0.24
        )
        contacts.extend(
            dict(joint=N[j], start=int(a), stop=int(b), type="estimated_ground")
            for a, b in np.flatnonzero(np.diff(np.r_[False, near, False])).reshape(-1, 2)
            if b - a >= 3
        )
    return contacts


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
