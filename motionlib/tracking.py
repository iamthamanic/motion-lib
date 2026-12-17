"""ByteTrack-style multi-person association (MIT algorithm, self-contained).

Reference: Zhang et al., ByteTrack (ECCV 2022). We implement the two-stage
high/low score matching with Kalman-free constant-velocity prediction so the
library stays dependency-light. No YOLO weights are bundled.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import linear_sum_assignment


@dataclass
class Track:
    track_id: int
    hits: int = 0
    time_since_update: int = 0
    score: float = 0.0
    center: np.ndarray = field(default_factory=lambda: np.zeros(2))
    velocity: np.ndarray = field(default_factory=lambda: np.zeros(2))
    history: list = field(default_factory=list)

    def predict(self) -> np.ndarray:
        return self.center + self.velocity


class ByteTracker:
    """Associate detections (cx, cy, score) across frames with high/low thresholds."""

    def __init__(
        self,
        high_thresh: float = 0.6,
        low_thresh: float = 0.1,
        match_thresh: float = 0.12,
        max_age: int = 30,
    ):
        self.high_thresh = high_thresh
        self.low_thresh = low_thresh
        self.match_thresh = match_thresh
        self.max_age = max_age
        self.tracks: list[Track] = []
        self._next_id = 1
        self.frame = 0

    def _match(self, tracks: list[Track], dets: np.ndarray) -> tuple[list, list, list]:
        if not tracks or len(dets) == 0:
            return [], list(range(len(tracks))), list(range(len(dets)))
        pred = np.stack([t.predict() for t in tracks])
        costs = np.linalg.norm(pred[:, None, :] - dets[None, :, :2], axis=-1)
        ii, jj = linear_sum_assignment(costs)
        matched, u_t, u_d = [], set(range(len(tracks))), set(range(len(dets)))
        for i, j in zip(ii, jj):
            if costs[i, j] > self.match_thresh:
                continue
            matched.append((i, j))
            u_t.discard(i)
            u_d.discard(j)
        return matched, list(u_t), list(u_d)

    def update(self, detections: list[tuple[float, float, float]]) -> list[Track]:
        """detections: list of (cx_norm, cy_norm, score). Returns active tracks."""
        self.frame += 1
        dets = np.array(detections, float).reshape(-1, 3) if detections else np.zeros((0, 3))
        high = dets[dets[:, 2] >= self.high_thresh]
        low = dets[(dets[:, 2] >= self.low_thresh) & (dets[:, 2] < self.high_thresh)]

        for t in self.tracks:
            t.time_since_update += 1

        # Stage 1: high-score match
        matched, u_tracks, u_high = self._match(self.tracks, high)
        for ti, di in matched:
            self._update_track(self.tracks[ti], high[di])

        # Stage 2: unmatched tracks ↔ low-score dets
        remain = [self.tracks[i] for i in u_tracks]
        matched2, u_tracks2, _ = self._match(remain, low)
        for local_i, di in matched2:
            self._update_track(remain[local_i], low[di])
            u_tracks.remove(self.tracks.index(remain[local_i]))

        # New tracks from unmatched high detections
        for di in u_high:
            self.tracks.append(
                Track(
                    track_id=self._next_id,
                    hits=1,
                    center=high[di, :2].copy(),
                    score=float(high[di, 2]),
                    history=[(self.frame, high[di, :2].copy())],
                )
            )
            self._next_id += 1

        # Age out
        self.tracks = [t for t in self.tracks if t.time_since_update <= self.max_age]
        return [t for t in self.tracks if t.time_since_update == 0]

    def _update_track(self, track: Track, det: np.ndarray) -> None:
        new_c = det[:2]
        if track.hits > 0:
            track.velocity = 0.7 * track.velocity + 0.3 * (new_c - track.center)
        track.center = new_c
        track.score = float(det[2])
        track.hits += 1
        track.time_since_update = 0
        track.history.append((self.frame, new_c.copy()))


def associate_poses(
    centers: list[np.ndarray],
    scores: list[float],
    tracker: ByteTracker,
) -> dict[int, int]:
    """Map detection index → track_id using ByteTracker update."""
    dets = [
        (float(c[0]), float(c[1]), float(s))
        for c, s in zip(centers, scores)
    ]
    active = tracker.update(dets)
    # Match by nearest centre among just-updated tracks
    if not active or not centers:
        return {}
    mapping = {}
    used = set()
    for i, c in enumerate(centers):
        best, best_d = None, 1e9
        for t in active:
            if t.track_id in used:
                continue
            d = float(np.linalg.norm(t.center - np.asarray(c[:2], float)))
            if d < best_d:
                best, best_d = t.track_id, d
        if best is not None and best_d < tracker.match_thresh * 2:
            mapping[i] = best
            used.add(best)
    return mapping
