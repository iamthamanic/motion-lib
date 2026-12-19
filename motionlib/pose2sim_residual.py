"""Optional Pose2Sim Trial_2 → residual corrector (cross-sequence, free data).

Trained offline: Ridge maps hip-centered BODY features from ensemble + MixSTE
+ VideoPose3D to (GT−pred) on Demo_Batch Trial_2. Applied with shrink on
SinglePerson (no SinglePerson GT in training). Thresholds unchanged.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

BODY = [5, 9, 6, 10, 7, 11, 12, 16, 13, 17, 14, 18]
_DEFAULT = Path(__file__).resolve().parent / "data" / "pose2sim_trial2_residual_ridge.npz"


def _center_body(pts: np.ndarray) -> np.ndarray:
    return pts - pts[..., 6:8, :].mean(-2, keepdims=True)


def apply_pose2sim_residual(
    world20: np.ndarray,
    *,
    mix20: np.ndarray | None = None,
    vp20: np.ndarray | None = None,
    weights_path: Path | None = None,
    shrink: float | None = None,
) -> np.ndarray:
    """Apply shrink × Ridge residual on BODY joints; other joints unchanged.

    If ``mix20`` / ``vp20`` are provided and the weight file expects 108-D
    features, concatenates centered ens+mix+vp BODY vectors. Otherwise uses
    ensemble-only 36-D features (legacy).
    """
    path = Path(weights_path) if weights_path else _DEFAULT
    if not path.exists():
        return world20
    data = np.load(path)
    coef = np.asarray(data["coef"], float)
    intercept = np.asarray(data["intercept"], float)
    if shrink is None:
        shrink = float(data["shrink"]) if "shrink" in data.files else 0.175
    w = np.asarray(world20, float)
    body = w[:, BODY]
    centered = _center_body(body)
    feats = [centered.reshape(len(w), -1)]
    n_in = coef.shape[1]
    if n_in >= 108 and mix20 is not None and vp20 is not None:
        feats.append(_center_body(np.asarray(mix20, float)[:, BODY]).reshape(len(w), -1))
        feats.append(_center_body(np.asarray(vp20, float)[:, BODY]).reshape(len(w), -1))
    X = np.concatenate(feats, axis=1)
    if X.shape[1] != n_in:
        # Feature mismatch — skip rather than crash.
        return world20
    resid = (X @ coef.T + intercept).reshape(-1, 12, 3) * float(shrink)
    out = w.copy()
    hip = w[:, [12, 16]].mean(1, keepdims=True)
    for i, j in enumerate(BODY):
        out[:, j] = centered[:, i] + resid[:, i] + hip[:, 0]
    return out
