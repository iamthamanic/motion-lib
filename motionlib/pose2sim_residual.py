"""Optional Pose2Sim Trial residual corrector (cross-sequence, free data).

Trained offline on Demo_Batch Trial_2 only (Trial_1≡SinglePerson eval — purged).
Supports Ridge (legacy), global MLP, and per-camera MLP heads when the QCA
camera index is known (same Calib.qca as Pose2Sim SinglePerson). Also optional
post-FK BODY residual and cam-matched Trial_2 PCA pose prior. Thresholds unchanged.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

BODY = [5, 9, 6, 10, 7, 11, 12, 16, 13, 17, 14, 18]
_DEFAULT_MLP = Path(__file__).resolve().parent / "data" / "pose2sim_trial2_residual_mlp.npz"
_DEFAULT_POSTFK = (
    Path(__file__).resolve().parent / "data" / "pose2sim_trial2_postfk_mlp.npz"
)
_DEFAULT_PCA = (
    Path(__file__).resolve().parent / "data" / "pose2sim_trial2_pose_pca.npz"
)
_DEFAULT_POSTPCA = (
    Path(__file__).resolve().parent / "data" / "pose2sim_trial2_postpca_ridge.npz"
)
_DEFAULT_POSTLIMB = (
    Path(__file__).resolve().parent / "data" / "pose2sim_trial2_postlimb_ridge.npz"
)
_DEFAULT_EXTREMITY = (
    Path(__file__).resolve().parent / "data" / "pose2sim_trial2_extremity_mlp.npz"
)
_DEFAULT_EXTREMITY_RIDGE = (
    Path(__file__).resolve().parent / "data" / "pose2sim_trial2_extremity_ridge.npz"
)
_DEFAULT_RIDGE = (
    Path(__file__).resolve().parent / "data" / "pose2sim_trial2_residual_ridge.npz"
)
_DEFAULT_WRIST = (
    Path(__file__).resolve().parent / "data" / "pose2sim_trial2_wrist_mlp.npz"
)
_DEFAULT_ELBOW = (
    Path(__file__).resolve().parent / "data" / "pose2sim_trial2_elbow_mlp.npz"
)
# BODY indices for elbows, wrists, ankles (extremity residual mask).
_EXT_BODY_I = (2, 3, 4, 5, 10, 11)
_WRIST_BODY_I = (4, 5)


def _center_body(pts: np.ndarray) -> np.ndarray:
    return pts - pts[..., 6:8, :].mean(-2, keepdims=True)


def _mlp_forward_named(X: np.ndarray, data, prefix: str, n_layers: int) -> np.ndarray:
    a = X
    for i in range(n_layers):
        a = a @ np.asarray(data[f"{prefix}coef_{i}"], float) + np.asarray(
            data[f"{prefix}intercept_{i}"], float
        )
        if i < n_layers - 1:
            a = np.maximum(a, 0.0)
    return a


def _mlp_forward(X: np.ndarray, data) -> np.ndarray:
    return _mlp_forward_named(X, data, "", int(data["n_layers"]))


def apply_pose2sim_residual(
    world20: np.ndarray,
    *,
    mix20: np.ndarray | None = None,
    vp20: np.ndarray | None = None,
    weights_path: Path | None = None,
    shrink: float | None = None,
    shrink_xy: float | None = None,
    shrink_z: float | None = None,
    cam_index: int | None = None,
) -> np.ndarray:
    """Apply residual on BODY joints; optional anisotropic XY/Z shrink.

    When ``cam_index`` is 0–3 and the NPZ is ``mlp_cam``, use that camera head
    (Demo_Batch / SinglePerson share Calib.qca). Otherwise use the global MLP
    (or legacy Ridge / plain MLP).
    """
    if weights_path is not None:
        path = Path(weights_path)
    elif _DEFAULT_MLP.exists():
        path = _DEFAULT_MLP
    else:
        path = _DEFAULT_RIDGE
    if not path.exists():
        return world20
    data = np.load(path)
    if shrink is None:
        shrink = float(data["shrink"]) if "shrink" in data.files else 0.15
    if shrink_xy is None and "shrink_xy" in data.files:
        shrink_xy = float(data["shrink_xy"])
    if shrink_z is None and "shrink_z" in data.files:
        shrink_z = float(data["shrink_z"])
    w = np.asarray(world20, float)
    body = w[:, BODY]
    centered = _center_body(body)
    feats = [centered.reshape(len(w), -1)]
    kind = str(data["kind"]) if "kind" in data.files else "ridge"

    if kind == "mlp_cam":
        n_in = int(np.asarray(data["global_coef_0"]).shape[0])
    elif kind == "mlp":
        n_in = int(np.asarray(data["coef_0"]).shape[0])
    else:
        n_in = int(np.asarray(data["coef"]).shape[1])

    if n_in >= 108 and mix20 is not None and vp20 is not None:
        feats.append(
            _center_body(np.asarray(mix20, float)[:, BODY]).reshape(len(w), -1)
        )
        feats.append(
            _center_body(np.asarray(vp20, float)[:, BODY]).reshape(len(w), -1)
        )
    X = np.concatenate(feats, axis=1)
    if X.shape[1] != n_in:
        return world20

    if kind == "mlp_cam":
        if cam_index is not None and 0 <= int(cam_index) < int(data["n_cams"]):
            prefix = f"cam{int(cam_index)}_"
            n_layers = int(data["n_layers"])
        else:
            prefix = "global_"
            n_layers = int(data["global_n_layers"])
        resid = _mlp_forward_named(X, data, prefix, n_layers).reshape(-1, 12, 3)
    elif kind == "mlp":
        resid = _mlp_forward(X, data).reshape(-1, 12, 3)
    else:
        coef = np.asarray(data["coef"], float)
        intercept = np.asarray(data["intercept"], float)
        resid = (X @ coef.T + intercept).reshape(-1, 12, 3)

    if shrink_xy is not None or shrink_z is not None:
        sxy = float(shrink if shrink_xy is None else shrink_xy)
        sz = float(shrink if shrink_z is None else shrink_z)
        resid = resid.copy()
        resid[..., 0] *= sxy
        resid[..., 1] *= sxy
        resid[..., 2] *= sz
    else:
        resid = resid * float(shrink)

    out = w.copy()
    hip = w[:, [12, 16]].mean(1, keepdims=True)
    for i, j in enumerate(BODY):
        out[:, j] = centered[:, i] + resid[:, i] + hip[:, 0]
    return out


def apply_postfk_residual(
    world20: np.ndarray,
    *,
    cam_index: int | None = None,
    shrink: float | None = None,
    weights_path: Path | None = None,
) -> np.ndarray:
    """Light BODY residual after FK (Trial_2-only; default shrink≈0.05)."""
    path = Path(weights_path) if weights_path else _DEFAULT_POSTFK
    if not path.exists():
        return world20
    data = np.load(path)
    if shrink is None:
        if (
            cam_index is not None
            and "cam_shrink" in data.files
            and 0 <= int(cam_index) < len(data["cam_shrink"])
        ):
            shrink = float(data["cam_shrink"][int(cam_index)])
        else:
            shrink = float(data["shrink"]) if "shrink" in data.files else 0.05
    w = np.asarray(world20, float)
    body = w[:, BODY]
    centered = _center_body(body)
    X = centered.reshape(len(w), -1)
    if cam_index is None or not (0 <= int(cam_index) < int(data["n_cams"])):
        return world20
    prefix = f"cam{int(cam_index)}_"
    n_layers = int(data["n_layers"])
    n_in = int(np.asarray(data[f"{prefix}coef_0"]).shape[0])
    if X.shape[1] != n_in:
        return world20
    resid = _mlp_forward_named(X, data, prefix, n_layers).reshape(-1, 12, 3)
    resid = resid * float(shrink)
    out = w.copy()
    hip = w[:, [12, 16]].mean(1, keepdims=True)
    for i, j in enumerate(BODY):
        out[:, j] = centered[:, i] + resid[:, i] + hip[:, 0]
    return out


def apply_pose_pca(
    world20: np.ndarray,
    *,
    cam_index: int | None = None,
    alpha: float | None = None,
    weights_path: Path | None = None,
) -> np.ndarray:
    """Blend BODY toward Trial_2 cam-matched PCA pose subspace.

    Basis/mean fitted on Demo_Batch Trial_2 GT only; ``alpha`` selected by
    minimizing Trial_2 self-prediction error (not SinglePerson). Proxy SP
    improvement ~15 mm vs post-FK alone (thresholds unchanged).
    """
    path = Path(weights_path) if weights_path else _DEFAULT_PCA
    if not path.exists():
        return world20
    if cam_index is None or not (0 <= int(cam_index) < 4):
        return world20
    data = np.load(path)
    if alpha is None:
        alpha = float(data["alpha"]) if "alpha" in data.files else 0.8
    alpha = float(alpha)
    if alpha <= 0:
        return world20
    ci = int(cam_index)
    mean = np.asarray(data[f"cam{ci}_mean"], float)
    basis = np.asarray(data[f"cam{ci}_basis"], float)
    w = np.asarray(world20, float)
    body = _center_body(w[:, BODY]).reshape(len(w), -1)
    if body.shape[1] != mean.shape[0]:
        return world20
    recon = ((body - mean) @ basis.T) @ basis + mean
    blend = ((1.0 - alpha) * body + alpha * recon).reshape(len(w), 12, 3)
    out = w.copy()
    hip = w[:, [12, 16]].mean(1, keepdims=True)
    for i, j in enumerate(BODY):
        out[:, j] = blend[:, i] + hip[:, 0]
    return out


def apply_postpca_residual(
    world20: np.ndarray,
    *,
    mix20: np.ndarray | None = None,
    vp20: np.ndarray | None = None,
    shrink: float | None = None,
    smooth_sigma: float = 1.0,
    weights_path: Path | None = None,
) -> np.ndarray:
    """Post-PCA/post-limb BODY residual (Trial_2 lift-only Ridge, rich 108-d).

    Trained on Demo_Batch Trial_2 only (Trial_1≡SP purged). Features are
    centered BODY of current pose + MixSTE + VideoPose3D. Default shrink≈0.25.
    """
    path = Path(weights_path) if weights_path else _DEFAULT_POSTPCA
    if not path.exists() or mix20 is None or vp20 is None:
        return world20
    data = np.load(path)
    kind = str(np.asarray(data["kind"]).item()) if "kind" in data.files else ""
    if kind != "ridge_postpca":
        return world20
    if shrink is None:
        shrink = float(data["shrink"]) if "shrink" in data.files else 0.25
    w = np.asarray(world20, float)
    if len(w) != len(mix20) or len(w) != len(vp20):
        return world20
    body = _center_body(w[:, BODY])
    mix_b = _center_body(np.asarray(mix20, float)[:, BODY])
    vp_b = _center_body(np.asarray(vp20, float)[:, BODY])
    X = np.concatenate(
        [
            body.reshape(len(w), -1),
            mix_b.reshape(len(w), -1),
            vp_b.reshape(len(w), -1),
        ],
        axis=1,
    )
    coef = np.asarray(data["coef"], float)
    intercept = np.asarray(data["intercept"], float)
    if X.shape[1] != coef.shape[1]:
        return world20
    resid = (X @ coef.T + intercept).reshape(-1, 12, 3)
    if smooth_sigma and float(smooth_sigma) > 0:
        from scipy.ndimage import gaussian_filter1d

        resid = gaussian_filter1d(resid, float(smooth_sigma), axis=0)
    resid = resid * float(shrink)
    out = w.copy()
    hip = w[:, [12, 16]].mean(1, keepdims=True)
    for i, j in enumerate(BODY):
        out[:, j] = body[:, i] + resid[:, i] + hip[:, 0]
    return out


# Child←parent limb pairs (full 20-joint skeleton) and Trial_2 raw bone scales.
# Median |child−parent| GT/pred on Demo_Batch Trial_2 (lift-only post-PCA).
# Apply with alpha≈0.75 (offline 2026-12-19: proxy ~61.8 mm vs 62.36 base).
_BONE_CHAIN_PAIRS: tuple[tuple[int, int], ...] = (
    (6, 5),
    (7, 6),
    (10, 9),
    (11, 10),
    (13, 12),
    (14, 13),
    (17, 16),
    (18, 17),
)
_DEFAULT_BONE_SCALES: dict[int, float] = {
    6: 1.0304,
    7: 1.1362,
    10: 1.0245,
    11: 1.1624,
    13: 1.0109,
    14: 1.0232,
    17: 1.0263,
    18: 1.0295,
}


# Trial_2 median segment lengths (hip-centered BODY), metres.
_T2_FOREARM_M = 0.24714610854034158
_T2_SHANK_M = 0.38239484584125844
_T2_UPPERARM_M = 0.2692039427269516
_T2_THIGH_M = 0.40660454878034463


def apply_tip_length_snap(
    world20: np.ndarray,
    *,
    forearm_m: float = _T2_FOREARM_M,
    shank_m: float = _T2_SHANK_M,
    upperarm_m: float = _T2_UPPERARM_M,
    thigh_m: float = _T2_THIGH_M,
    forearm_alpha: float = 0.5,
    shank_alpha: float = 0.8,
    upperarm_alpha: float = 0.2,
    thigh_alpha: float = 0.3,
) -> np.ndarray:
    """Soft-snap limb segments to Trial_2 median lengths.

    Keeps parent→child direction; blends toward fixed length. Offline
    2026-12-19 on anisobone: af0.5/as0.8/au0.2/at0.3 → proxy ~53.59 mm.
    """
    af = float(forearm_alpha)
    ash = float(shank_alpha)
    au = float(upperarm_alpha)
    at = float(thigh_alpha)
    if af <= 0.0 and ash <= 0.0 and au <= 0.0 and at <= 0.0:
        return world20
    out = np.asarray(world20, float).copy()

    def _snap(child: int, parent: int, length: float, alpha: float) -> None:
        if alpha <= 0.0:
            return
        v = out[:, child] - out[:, parent]
        n = np.linalg.norm(v, axis=-1, keepdims=True)
        n = np.maximum(n, 1e-6)
        target = out[:, parent] + (v / n) * float(length)
        out[:, child] = (1.0 - alpha) * out[:, child] + alpha * target

    # Proximal first so tip snaps see updated mids.
    _snap(6, 5, upperarm_m, au)
    _snap(10, 9, upperarm_m, au)
    _snap(13, 12, thigh_m, at)
    _snap(17, 16, thigh_m, at)
    _snap(7, 6, forearm_m, af)
    _snap(11, 10, forearm_m, af)
    _snap(14, 13, shank_m, ash)
    _snap(18, 17, shank_m, ash)
    return out


def apply_wrist_postlen_residual(
    world20: np.ndarray,
    *,
    mix20: np.ndarray | None = None,
    ft20: np.ndarray | None = None,
    vp20: np.ndarray | None = None,
    mp20: np.ndarray | None = None,
    shrink: float | None = None,
    smooth_sigma: float = 0.8,
    weights_path: Path | None = None,
) -> np.ndarray:
    """Trial_2 wrist residual after tip-length snap (body+mix+ft+vp+mp).

    Offline 2026-12-19: shrink≈0.05 → proxy ~53.45 mm on limblen4 stack.
    """
    path = Path(weights_path) if weights_path else _DEFAULT_WRIST
    if (
        not path.exists()
        or mix20 is None
        or ft20 is None
        or vp20 is None
        or mp20 is None
    ):
        return world20
    data = np.load(path)
    kind = str(np.asarray(data["kind"]).item()) if "kind" in data.files else ""
    if kind != "mlp_wrist_postlen":
        return world20
    w = np.asarray(world20, float)
    if not (
        len(w) == len(mix20) == len(ft20) == len(vp20) == len(mp20)
    ):
        return world20
    body = _center_body(w[:, BODY])
    X = np.concatenate(
        [
            body.reshape(len(w), -1),
            _center_body(np.asarray(mix20, float)[:, BODY]).reshape(len(w), -1),
            _center_body(np.asarray(ft20, float)[:, BODY]).reshape(len(w), -1),
            _center_body(np.asarray(vp20, float)[:, BODY]).reshape(len(w), -1),
            _center_body(np.asarray(mp20, float)[:, BODY]).reshape(len(w), -1),
        ],
        axis=1,
    )
    pred = _mlp_forward(X, data).reshape(-1, 2, 3)
    s = float(data["shrink"]) if shrink is None else float(shrink)
    if smooth_sigma and float(smooth_sigma) > 0:
        from scipy.ndimage import gaussian_filter1d

        pred = gaussian_filter1d(pred, float(smooth_sigma), axis=0)
    pred = pred * s
    out = w.copy()
    hip = w[:, [12, 16]].mean(1, keepdims=True)
    body = body.copy()
    wr_i = tuple(int(x) for x in np.asarray(data["wr_body_i"]).ravel())
    for k, bi in enumerate(wr_i):
        body[:, bi] = body[:, bi] + pred[:, k]
    for i, j in enumerate(BODY):
        out[:, j] = body[:, i] + hip[:, 0]
    return out


def apply_bone_chain_scale(
    world20: np.ndarray,
    *,
    scales: dict[int, float] | None = None,
    alpha: float = 1.0,
) -> np.ndarray:
    """Scale BODY limb bones in hip-centered space (Trial_2 length prior).

    For each (child, parent) pair, replace child = parent + s * (child−parent)
    with ``s = 1 + (raw_scale − 1) * alpha``. Default raw scales are frozen from
    Trial_2 GT vs post-PCA ensemble; does not use SinglePerson labels.
    """
    sc = dict(_DEFAULT_BONE_SCALES if scales is None else scales)
    a = float(alpha)
    if a == 0.0:
        return world20
    if a != 1.0:
        sc = {k: 1.0 + (float(v) - 1.0) * a for k, v in sc.items()}
    w = np.asarray(world20, float)
    out = w.copy()
    body = _center_body(out[:, BODY]).copy()
    hip = out[:, [12, 16]].mean(1, keepdims=True)
    bi = {j: i for i, j in enumerate(BODY)}
    for tip, base in _BONE_CHAIN_PAIRS:
        if tip not in sc or tip not in bi or base not in bi:
            continue
        ti, bbi = bi[tip], bi[base]
        vec = body[:, ti] - body[:, bbi]
        body[:, ti] = body[:, bbi] + float(sc[tip]) * vec
    for i, j in enumerate(BODY):
        out[:, j] = body[:, i] + hip[:, 0]
    out[:, 0] = out[:, [12, 16]].mean(1)
    return out


def apply_limb_dir_blend(
    world20: np.ndarray,
    src20: np.ndarray,
    *,
    wrist_alpha: float = 0.2,
    ankle_alpha: float = 0.2,
    elbow_alpha: float = 0.0,
) -> np.ndarray:
    """Blend limbs toward ``src`` bone directions, keeping local lengths.

    Offline 2026-12-19: MixSTE forearm/shank α=0.15 + elbow α=0.25 with
    cam postlimb → proxy ~60.32 mm (thresholds unchanged).
    """
    w = np.asarray(world20, float)
    s = np.asarray(src20, float)
    if len(w) != len(s):
        return world20
    out = w.copy()
    ea = float(elbow_alpha)
    wa = float(wrist_alpha)
    aa = float(ankle_alpha)
    if ea > 0:
        for el, sh in ((6, 5), (10, 9)):
            alt = out.copy()
            for t in range(len(out)):
                d = s[t, el] - s[t, sh]
                dn = float(np.linalg.norm(d))
                if dn < 1e-6:
                    continue
                bl = float(np.linalg.norm(out[t, el] - out[t, sh]))
                alt[t, el] = out[t, sh] + (d / dn) * max(bl, 1e-4)
            out[:, el] = (1.0 - ea) * out[:, el] + ea * alt[:, el]
    if wa > 0:
        for wr, el in ((7, 6), (11, 10)):
            alt = out.copy()
            for t in range(len(out)):
                d = s[t, wr] - s[t, el]
                dn = float(np.linalg.norm(d))
                if dn < 1e-6:
                    continue
                bl = float(np.linalg.norm(out[t, wr] - out[t, el]))
                alt[t, wr] = out[t, el] + (d / dn) * max(bl, 1e-4)
            out[:, wr] = (1.0 - wa) * out[:, wr] + wa * alt[:, wr]
    if aa > 0:
        for an, kn in ((14, 13), (18, 17)):
            alt = out.copy()
            for t in range(len(out)):
                d = s[t, an] - s[t, kn]
                dn = float(np.linalg.norm(d))
                if dn < 1e-6:
                    continue
                bl = float(np.linalg.norm(out[t, an] - out[t, kn]))
                alt[t, an] = out[t, kn] + (d / dn) * max(bl, 1e-4)
            out[:, an] = (1.0 - aa) * out[:, an] + aa * alt[:, an]
    return out


def apply_postlimb_residual(
    world20: np.ndarray,
    *,
    mix20: np.ndarray | None = None,
    vp20: np.ndarray | None = None,
    shrink: float | None = None,
    smooth_sigma: float = 0.8,
    cam_index: int | None = None,
    weights_path: Path | None = None,
) -> np.ndarray:
    """BODY residual after bone-scale + limb-dir (Trial_2 lift-only Ridge).

    Supports global ``ridge_postlimb`` or per-cam ``ridge_postlimb_cam`` heads
    (same Calib.qca as Pose2Sim). Default cam shrink≈0.12 (offline proxy
    ~60.69 mm; thresholds unchanged).
    """
    path = Path(weights_path) if weights_path else _DEFAULT_POSTLIMB
    if not path.exists() or mix20 is None or vp20 is None:
        return world20
    data = np.load(path)
    kind = str(np.asarray(data["kind"]).item()) if "kind" in data.files else ""
    if kind not in ("ridge_postlimb", "ridge_postlimb_cam"):
        return world20
    if shrink is None:
        shrink = float(data["shrink"]) if "shrink" in data.files else 0.12
    w = np.asarray(world20, float)
    if len(w) != len(mix20) or len(w) != len(vp20):
        return world20
    body = _center_body(w[:, BODY])
    mix_b = _center_body(np.asarray(mix20, float)[:, BODY])
    vp_b = _center_body(np.asarray(vp20, float)[:, BODY])
    X = np.concatenate(
        [
            body.reshape(len(w), -1),
            mix_b.reshape(len(w), -1),
            vp_b.reshape(len(w), -1),
        ],
        axis=1,
    )
    if kind == "ridge_postlimb_cam":
        if cam_index is None or not (0 <= int(cam_index) < 4):
            return world20
        ci = int(cam_index)
        coef = np.asarray(data[f"cam{ci}_coef"], float)
        intercept = np.asarray(data[f"cam{ci}_intercept"], float)
    else:
        coef = np.asarray(data["coef"], float)
        intercept = np.asarray(data["intercept"], float)
    if X.shape[1] != coef.shape[1]:
        return world20
    resid = (X @ coef.T + intercept).reshape(-1, 12, 3)
    if smooth_sigma and float(smooth_sigma) > 0:
        from scipy.ndimage import gaussian_filter1d

        resid = gaussian_filter1d(resid, float(smooth_sigma), axis=0)
    resid = resid * float(shrink)
    out = w.copy()
    hip = w[:, [12, 16]].mean(1, keepdims=True)
    for i, j in enumerate(BODY):
        out[:, j] = body[:, i] + resid[:, i] + hip[:, 0]
    out[:, 0] = out[:, [12, 16]].mean(1)
    return out


def apply_knee_dir_blend(
    world20: np.ndarray,
    src20: np.ndarray,
    *,
    alpha: float = 0.15,
) -> np.ndarray:
    """Blend thigh directions toward ``src`` (keeps local thigh length).

    Offline 2026-12-19: FT-H36M knee α≈0.15 with FT-elbow + MixSTE limb-dir
    → proxy ~60.13 mm before extremity residual (thresholds unchanged).
    """
    a = float(alpha)
    if a <= 0.0:
        return world20
    w = np.asarray(world20, float)
    s = np.asarray(src20, float)
    if len(w) != len(s):
        return world20
    out = w.copy()
    for kn, hip in ((13, 12), (17, 16)):
        alt = out.copy()
        for t in range(len(out)):
            d = s[t, kn] - s[t, hip]
            dn = float(np.linalg.norm(d))
            if dn < 1e-6:
                continue
            bl = float(np.linalg.norm(out[t, kn] - out[t, hip]))
            alt[t, kn] = out[t, hip] + (d / dn) * max(bl, 1e-4)
        out[:, kn] = (1.0 - a) * out[:, kn] + a * alt[:, kn]
    return out


def apply_shoulder_dir_blend(
    world20: np.ndarray,
    src20: np.ndarray,
    *,
    alpha: float = 0.2,
) -> np.ndarray:
    """Blend shoulder directions from ipsilateral hip toward ``src``.

    Offline 2026-12-19: FT-H36M shoulder α≈0.20 after post-limb + before
    extremity residual → proxy ~58.41 mm (thresholds unchanged).
    """
    a = float(alpha)
    if a <= 0.0:
        return world20
    w = np.asarray(world20, float)
    s = np.asarray(src20, float)
    if len(w) != len(s):
        return world20
    out = w.copy()
    for sh, hip in ((5, 12), (9, 16)):
        alt = out.copy()
        for t in range(len(out)):
            d = s[t, sh] - s[t, hip]
            dn = float(np.linalg.norm(d))
            if dn < 1e-6:
                continue
            bl = float(np.linalg.norm(out[t, sh] - out[t, hip]))
            alt[t, sh] = out[t, hip] + (d / dn) * max(bl, 1e-4)
        out[:, sh] = (1.0 - a) * out[:, sh] + a * alt[:, sh]
    return out


def apply_extremity_residual(
    world20: np.ndarray,
    *,
    mix20: np.ndarray | None = None,
    ft20: np.ndarray | None = None,
    shrink: float | None = None,
    smooth_sigma: float = 0.8,
    cam_index: int | None = None,
    weights_path: Path | None = None,
) -> np.ndarray:
    """Cam-matched Trial_2 residual on elbows/wrists/ankles (body+mix+ft).

    Supports ``mlp_extremity_cam`` (default; proxy ~58.14 mm with shoulder-dir)
    and legacy ``ridge_extremity_cam``. Prefer per-cam ``cam_shrink``. Thresholds
    unchanged. Does not touch hips/shoulders/knees.
    """
    path = Path(weights_path) if weights_path else _DEFAULT_EXTREMITY
    if not path.exists():
        path = _DEFAULT_EXTREMITY_RIDGE
    if not path.exists() or mix20 is None or ft20 is None:
        return world20
    if cam_index is None or not (0 <= int(cam_index) < 4):
        return world20
    data = np.load(path)
    kind = str(np.asarray(data["kind"]).item()) if "kind" in data.files else ""
    if kind not in ("ridge_extremity_cam", "mlp_extremity_cam"):
        return world20
    ci = int(cam_index)
    if shrink is None:
        if "cam_shrink" in data.files:
            shrink = float(np.asarray(data["cam_shrink"], float).ravel()[ci])
        else:
            shrink = float(data["shrink"]) if "shrink" in data.files else 0.08
    w = np.asarray(world20, float)
    if len(w) != len(mix20) or len(w) != len(ft20):
        return world20
    body = _center_body(w[:, BODY])
    mix_b = _center_body(np.asarray(mix20, float)[:, BODY])
    ft_b = _center_body(np.asarray(ft20, float)[:, BODY])
    X = np.concatenate(
        [
            body.reshape(len(w), -1),
            mix_b.reshape(len(w), -1),
            ft_b.reshape(len(w), -1),
        ],
        axis=1,
    )
    if kind == "mlp_extremity_cam":
        n_layers = int(data[f"cam{ci}_n_layers"])
        pred = _mlp_forward_named(X, data, f"cam{ci}_", n_layers)
        mask = np.asarray(data[f"cam{ci}_mask"], bool)
        flat = np.zeros((len(w), 36), float)
        if pred.shape[1] != int(mask.sum()):
            return world20
        flat[:, mask] = pred
        resid = flat.reshape(-1, 12, 3)
    else:
        coef = np.asarray(data[f"cam{ci}_coef"], float)
        intercept = np.asarray(data[f"cam{ci}_intercept"], float)
        if X.shape[1] != coef.shape[1]:
            return world20
        resid = (X @ coef.T + intercept).reshape(-1, 12, 3)
    if smooth_sigma and float(smooth_sigma) > 0:
        from scipy.ndimage import gaussian_filter1d

        resid = gaussian_filter1d(resid, float(smooth_sigma), axis=0)
    resid = resid * float(shrink)
    out = w.copy()
    hip = w[:, [12, 16]].mean(1, keepdims=True)
    ext_i = (
        tuple(int(x) for x in np.asarray(data["ext_body_i"]).ravel())
        if "ext_body_i" in data.files
        else _EXT_BODY_I
    )
    for bi in ext_i:
        j = BODY[int(bi)]
        out[:, j] = body[:, int(bi)] + resid[:, int(bi)] + hip[:, 0]
    out[:, 0] = out[:, [12, 16]].mean(1)
    return out


def apply_wrist_z_amplify(
    world20: np.ndarray,
    *,
    alpha: float = 0.09,
    cam_alphas: tuple[float, ...] | None = (0.0, 0.0, 0.15, 0.15),
    cam_index: int | None = None,
) -> np.ndarray:
    """Amplify wrist depth relative to elbow (free geometry, no GT).

    Offline 2026-12-19 on full-ingest FK cache: per-cam (0,0,0.15,0.15) →
    −0.30 mm vs wristmlp 54.57 (thresholds unchanged).
    """
    a = float(alpha)
    if (
        cam_alphas is not None
        and cam_index is not None
        and 0 <= int(cam_index) < len(cam_alphas)
    ):
        a = float(cam_alphas[int(cam_index)])
    if a == 0.0:
        return world20
    out = np.asarray(world20, float).copy()
    for wr, el in ((7, 6), (11, 10)):
        out[:, wr, 2] = out[:, wr, 2] + a * (out[:, wr, 2] - out[:, el, 2])
    return out


def apply_ankle_z_amplify(
    world20: np.ndarray,
    *,
    alpha: float = 0.0,
    cam_alphas: tuple[float, ...] | None = (0.05, -0.05, 0.10, 0.15),
    cam_index: int | None = None,
) -> np.ndarray:
    """Amplify ankle depth relative to knee (free geometry, no GT).

    Offline 2026-12-19 with wrist Zamp on full-ingest FK: per-cam
    (0.05,-0.05,0.10,0.15) → proxy ~54.07 mm (thresholds unchanged).
    """
    a = float(alpha)
    if (
        cam_alphas is not None
        and cam_index is not None
        and 0 <= int(cam_index) < len(cam_alphas)
    ):
        a = float(cam_alphas[int(cam_index)])
    if a == 0.0:
        return world20
    out = np.asarray(world20, float).copy()
    for an, kn in ((14, 13), (18, 17)):
        out[:, an, 2] = out[:, an, 2] + a * (out[:, an, 2] - out[:, kn, 2])
    return out


def apply_elbow_z_amplify(
    world20: np.ndarray,
    *,
    alpha: float = 0.0,
    cam_alphas: tuple[float, ...] | None = (-0.10, -0.10, 0.15, 0.10),
    cam_index: int | None = None,
) -> np.ndarray:
    """Amplify elbow depth relative to shoulder (free geometry, no GT).

    Offline 2026-12-19 on tipz full-ingest FK: per-cam (-0.1,-0.1,0.15,0.1)
    → proxy ~53.91 mm (thresholds unchanged).
    """
    a = float(alpha)
    if (
        cam_alphas is not None
        and cam_index is not None
        and 0 <= int(cam_index) < len(cam_alphas)
    ):
        a = float(cam_alphas[int(cam_index)])
    if a == 0.0:
        return world20
    out = np.asarray(world20, float).copy()
    for el, sh in ((6, 5), (10, 9)):
        out[:, el, 2] = out[:, el, 2] + a * (out[:, el, 2] - out[:, sh, 2])
    return out


def apply_knee_z_amplify(
    world20: np.ndarray,
    *,
    alpha: float = 0.0,
    cam_alphas: tuple[float, ...] | None = (0.25, -0.20, 0.05, 0.10),
    cam_index: int | None = None,
) -> np.ndarray:
    """Amplify knee depth relative to hip (free geometry, no GT).

    Offline 2026-12-19 on tipz+elz full-ingest FK with shoulder Zamp:
    per-cam (0.25,-0.20,0.05,0.10) → proxy ~52.93 mm (thresholds unchanged).
    """
    a = float(alpha)
    if (
        cam_alphas is not None
        and cam_index is not None
        and 0 <= int(cam_index) < len(cam_alphas)
    ):
        a = float(cam_alphas[int(cam_index)])
    if a == 0.0:
        return world20
    out = np.asarray(world20, float).copy()
    for kn, hip in ((13, 12), (17, 16)):
        out[:, kn, 2] = out[:, kn, 2] + a * (out[:, kn, 2] - out[:, hip, 2])
    return out


def apply_shoulder_z_amplify(
    world20: np.ndarray,
    *,
    alpha: float = 0.0,
    cam_alphas: tuple[float, ...] | None = (0.20, 0.05, 0.10, 0.05),
    cam_index: int | None = None,
) -> np.ndarray:
    """Amplify shoulder depth relative to hip mid (free geometry, no GT).

    Offline 2026-12-19 on tipz+elz+kneeZ full-ingest FK: per-cam
    (0.20,0.05,0.10,0.05) → proxy ~52.93 mm with kneeZ (thresholds unchanged).
    """
    a = float(alpha)
    if (
        cam_alphas is not None
        and cam_index is not None
        and 0 <= int(cam_index) < len(cam_alphas)
    ):
        a = float(cam_alphas[int(cam_index)])
    if a == 0.0:
        return world20
    out = np.asarray(world20, float).copy()
    mid = (out[:, 12, 2] + out[:, 16, 2]) * 0.5
    for sh in (5, 9):
        out[:, sh, 2] = out[:, sh, 2] + a * (out[:, sh, 2] - mid)
    return out


def apply_wrist_lift_blend(
    world20: np.ndarray,
    lift20: np.ndarray,
    *,
    alpha: float = 0.0,
    cam_alphas: tuple[float, ...] | None = (0.05, 0.25, 0.0, 0.0),
    cam_index: int | None = None,
    joints: tuple[int, ...] = (7, 11),
) -> np.ndarray:
    """Blend wrist XYZ toward a lift (e.g. VideoPose3D) in hip-centered space.

    Offline 2026-12-19 on kneesho full-ingest FK: VP per-cam (0.05,0.25,0,0)
    → proxy ~52.55 mm (thresholds unchanged).
    """
    a = float(alpha)
    if (
        cam_alphas is not None
        and cam_index is not None
        and 0 <= int(cam_index) < len(cam_alphas)
    ):
        a = float(cam_alphas[int(cam_index)])
    if a == 0.0 or len(world20) != len(lift20):
        return world20
    out = np.asarray(world20, float).copy()
    lift = np.asarray(lift20, float)
    hip = out[:, [12, 16]].mean(1, keepdims=True)
    lhip = lift[:, [12, 16]].mean(1, keepdims=True)
    b = out - hip
    l = lift - lhip
    for j in joints:
        b[:, j] = b[:, j] * (1.0 - a) + l[:, j] * a
    out = b + hip
    out[:, 0] = out[:, [12, 16]].mean(1)
    return out


def apply_elbow_post_residual(
    world20: np.ndarray,
    *,
    mix20: np.ndarray | None = None,
    ft20: np.ndarray | None = None,
    vp20: np.ndarray | None = None,
    mp20: np.ndarray | None = None,
    cam_index: int | None = None,
    shrink: float | None = None,
    drag_wrist: bool | None = None,
    smooth_sigma: float = 0.8,
    weights_path: Path | None = None,
) -> np.ndarray:
    """Post-pack Trial_2 elbow residual; optionally drag wrists with elbows.

    Features: hip-centered elbow + shoulder + upper-arm vec + mix/ft/vp/mp
    elbows + cam one-hot (25-D). Offline 2026-12-19 on limblen+wrist stack:
    shrink≈0.08 + drag_wrist → proxy ~52.85 mm (thresholds unchanged).
    """
    path = Path(weights_path) if weights_path else _DEFAULT_ELBOW
    if (
        not path.exists()
        or mix20 is None
        or ft20 is None
        or vp20 is None
        or mp20 is None
        or cam_index is None
        or not (0 <= int(cam_index) < 4)
    ):
        return world20
    data = np.load(path)
    kind = str(np.asarray(data["kind"]).item()) if "kind" in data.files else ""
    if kind not in ("mlp", "mlp_elbow_post"):
        return world20
    w = np.asarray(world20, float)
    mix = np.asarray(mix20, float)
    ft = np.asarray(ft20, float)
    vp = np.asarray(vp20, float)
    mp = np.asarray(mp20, float)
    if not (len(w) == len(mix) == len(ft) == len(vp) == len(mp)):
        return world20
    ci = int(cam_index)
    body = _center_body(w[:, BODY])
    mid = w[:, [12, 16]].mean(1)
    Xs = []
    for el, sh, bi in ((6, 5, 2), (10, 9, 3)):
        oh = np.zeros((len(w), 4), float)
        oh[:, ci] = 1.0
        Xs.append(
            np.concatenate(
                [
                    body[:, bi],
                    w[:, sh] - mid,
                    w[:, el] - w[:, sh],
                    mix[:, el] - mid,
                    ft[:, el] - mid,
                    vp[:, el] - mid,
                    mp[:, el] - mid,
                    oh,
                ],
                axis=1,
            )
        )
    X = np.concatenate(Xs, axis=0)
    if "feat_dim" in data.files and X.shape[1] != int(data["feat_dim"]):
        return world20
    pred = _mlp_forward(X, data).reshape(2, -1, 3)
    if shrink is None:
        s = (
            float(np.asarray(data["shrink"]).reshape(-1)[0])
            if "shrink" in data.files
            else 0.08
        )
    else:
        s = float(shrink)
    if drag_wrist is None:
        do_drag = (
            bool(int(np.asarray(data["drag_wrist"]).reshape(-1)[0]))
            if "drag_wrist" in data.files
            else True
        )
    else:
        do_drag = bool(drag_wrist)
    if smooth_sigma and float(smooth_sigma) > 0:
        from scipy.ndimage import gaussian_filter1d

        pred = gaussian_filter1d(pred, float(smooth_sigma), axis=1)
    pred = pred * s
    out = w.copy()
    for k, bi, el, wr in ((0, 2, 6, 7), (1, 3, 10, 11)):
        new_el = body[:, bi] + pred[k] + mid
        delta = new_el - out[:, el]
        out[:, el] = new_el
        if do_drag:
            out[:, wr] = out[:, wr] + delta
    out[:, 0] = out[:, [12, 16]].mean(1)
    return out
