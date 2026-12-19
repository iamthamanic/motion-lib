"""Optional Pose2Sim Trial_2 → residual corrector (cross-sequence, free data).

Trained offline: Ridge(α=50) maps hip-centered BODY (12×3) ensemble features
to (GT−pred) on Demo_Batch Trial_2, applied with shrink=0.15 on SinglePerson
(full bench 89.78 mm at shrink=0.2; proxy prefers 0.15). Does not use
SinglePerson GT. Thresholds unchanged.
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
    weights_path: Path | None = None,
    shrink: float | None = None,
) -> np.ndarray:
    """Apply shrink × Ridge residual on BODY joints; other joints unchanged."""
    path = Path(weights_path) if weights_path else _DEFAULT
    if not path.exists():
        return world20
    data = np.load(path)
    coef = np.asarray(data["coef"], float)  # (36, 36)
    intercept = np.asarray(data["intercept"], float)  # (36,)
    if shrink is None:
        shrink = float(data["shrink"]) if "shrink" in data.files else 0.2
    w = np.asarray(world20, float)
    body = w[:, BODY]
    centered = _center_body(body)
    X = centered.reshape(len(w), -1)
    resid = (X @ coef.T + intercept).reshape(-1, 12, 3) * float(shrink)
    out = w.copy()
    hip = w[:, [12, 16]].mean(1, keepdims=True)
    for i, j in enumerate(BODY):
        out[:, j] = centered[:, i] + resid[:, i] + hip[:, 0]
    return out
